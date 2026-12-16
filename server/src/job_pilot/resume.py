"""Fact-check tailored resumes against the master, and compile them to PDFs of the target length.

Length: facts.yaml `resume.pages` (1-3), else the level default (config.target_pages). A tailored
build must have exactly that many pages, and with 2+ pages a last page at least half full. With
fallback=true (the master's relevant content can't fill it) it may have one page fewer.

A tailored .tex may only REORDER, DROP and lightly REWORD what is already in the master
(facts.yaml `resume_tex`, default resume/master.tex).

ERRORS (block the PDF):
  - header (everything before the first \\section) differs from the master
  - a protected section (facts.yaml `resume_protected_sections`, default [EDUCATION]) differs
  - an \\entry (job) of a keep-all section (facts.yaml `resume_keep_entries`, default [EXPERIENCE])
    is missing or changed: jobs stay, only their bullets may be dropped
  - a section named in either setting is missing from the master, or more than one section
    matches it (EXPERIENCE also matches WORK EXPERIENCE etc., see SECTION_ALIASES)
  - more \\item bullets than the master
  - a number not present in the master or facts.yaml
  - a number moved into a bullet whose closest master bullet doesn't contain it
  - a URL not present in the master
  - a claim word (led, managed, million, award, ...) not present in the master or facts.yaml
  - a tech/proper term (capital, digit or symbol, e.g. Kubernetes, C++, Node.js) not in the
    master or facts.yaml
WARNINGS (shown for review, do not block):
  - new ordinary lowercase words (rewording)
Layout changes in the preamble (margins, spacing) are allowed and not checked.

The MASTER (build_master) isn't fact-checked: it is the source of truth. Its build reports, though:
  - ERROR (refuses approval): a facts.yaml URL that isn't a link in the PDF
  - WARN: more pages than the source resume (facts.yaml `resume_source`), a link only on a tiny or
    generic word, hidelinks
"""
from __future__ import annotations

import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import config, paths, versions

DEFAULT_RESUME_TEX = "resume/master.tex"
DRAFT_NAME = "master.draft.tex"

# Words allowed in rewording without review noise (connectives etc.)
COMMON = set("""
a an the and or of to in on for with by from at as into via over under using use used
that which who while is are was were be been this these those its it their our my
across through within without than then also both each per all any new more most
""".split())

# New words that would add leadership / scale / impact claims -> ERROR if not in the source.
RISKY = set("""
led lead leading managed manager mentored mentoring team teams founded co-founded owned
users customers clients million millions billion thousand thousands scaled scalable scale
revenue saved increased improved boosted grew growth accelerated award awarded winner won
published patent senior expert spearheaded headed directed
""".split())

NUM_RE = re.compile(r"\d+(?:[.,/]\d+)*")
TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9+#./\-]*[A-Za-z0-9+#]|[A-Za-z0-9]")


class ResumeError(Exception):
    pass


# ---------------------------------------------------------------- text helpers
def strip_comments(tex: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", tex)


def body(tex: str) -> str:
    """The document body, comments stripped (a `\\begin{document}` inside a comment doesn't count)."""
    m = re.search(r"\\begin\{document\}(.*)\\end\{document\}", strip_comments(tex), re.S)
    if not m:
        raise ResumeError("No \\begin{document}...\\end{document} found")
    return m.group(1)


def items(tex: str) -> list[str]:
    """Each \\item's text (up to the next \\item or \\end{itemize})."""
    return re.findall(r"\\item(.*?)(?=\\item|\\end\{itemize\})", strip_comments(tex), re.S)


def overlap(a: str, b: str) -> float:
    wa, wb = set(a.lower().split()), set(b.lower().split())
    return len(wa & wb) / (len(wa | wb) or 1)


def urls(tex: str) -> set[str]:
    found = set(re.findall(r"\\href\{([^}]*)\}", tex)) | set(re.findall(r"\\url\{([^}]*)\}", tex))
    found |= {u for u in re.findall(r"\\projhead\{[^}]*\}\{([^}]*)\}", tex) if u.strip()}
    return found


def plain(tex: str) -> str:
    """LaTeX body -> roughly the visible text."""
    t = strip_comments(tex)
    t = re.sub(r"\\href\{[^}]*\}", "", t)                 # drop URL arg, keep link text
    t = re.sub(r"\\projhead\{([^}]*)\}\{[^}]*\}\{([^}]*)\}", r"\1 \2", t)
    t = re.sub(r"\\begin\{tabular\}\{(?:[^{}]|\{[^{}]*\})*\}", " ", t)   # column spec is layout
    t = re.sub(r"\\(begin|end)\{[^}]*\}(\[[^\]]*\])?(\{[^}]*\})?", " ", t)
    t = re.sub(r"\\fontsize\{[^}]*\}\{[^}]*\}", " ", t)
    t = re.sub(r"\\(vspace|hspace)\*?\{[^}]*\}", " ", t)
    t = re.sub(r"\\\\(\[[^\]]*\])?", " ", t)
    t = t.replace("\\%", "%").replace("\\&", "&").replace("\\#", "#").replace("\\_", "_")
    t = t.replace("--", "-").replace("\\textbar{}", "|").replace("\\textbar", "|")
    t = re.sub(r"\\[a-zA-Z]+\*?", " ", t)                 # remaining commands
    t = re.sub(r"[{}]", " ", t)
    return re.sub(r"\s+", " ", t)


def section(tex: str, name: str) -> str | None:
    """A section's content (comments stripped, whitespace normalized), or None if absent."""
    b = strip_comments(body(tex)) + "\\end{document}"
    title = r"\s+".join(re.escape(w) for w in name.split())
    m = re.search(rf"\\section\*?\{{\s*{title}\s*\}}(.*?)(?=\\section\*?\{{|\\end\{{document\}})",
                  b, re.S | re.I)
    return re.sub(r"\s+", " ", strip_comments(m.group(1))).strip() if m else None


# Other titles a resume uses for the same section. Used only when the exact title is absent.
SECTION_ALIASES = {
    "EXPERIENCE": ("WORK EXPERIENCE", "PROFESSIONAL EXPERIENCE", "RELEVANT EXPERIENCE", "EMPLOYMENT",
                   "EMPLOYMENT HISTORY", "WORK HISTORY", "INTERNSHIPS"),
    "EDUCATION": ("ACADEMICS", "ACADEMIC BACKGROUND", "EDUCATIONAL QUALIFICATIONS", "EDUCATION AND QUALIFICATIONS"),
}


def section_titles(tex: str) -> list[str]:
    """Every \\section title of the document, in order."""
    try:
        b = strip_comments(body(tex))
    except ResumeError:
        return []
    return [" ".join(t.split()) for t in re.findall(r"\\section\*?\{([^}]*)\}", b)]


def resolve_section(tex: str, name: str, setting: str) -> tuple[str | None, str | None]:
    """(the title `name` stands for in tex, None) or (None, an error message).
    An exact title (any case) wins. Otherwise exactly one alias must be present: a missing or
    ambiguous section is an error, never a skipped check."""
    titles = section_titles(tex)
    by_upper = {t.upper(): t for t in titles}
    if name.upper() in by_upper:
        return by_upper[name.upper()], None
    found = [by_upper[a] for a in SECTION_ALIASES.get(name.upper(), ()) if a in by_upper]
    if len(found) == 1:
        return found[0], None
    if found:
        return None, (f"`{setting}` names {name}, which could be any of these sections: {', '.join(found)}. "
                      f"List the ones you mean in `{setting}` in facts.yaml.")
    return None, (f"`{setting}` names {name}, but the master has no such section (it has: "
                  f"{', '.join(titles) or 'none'}). Set `{setting}` in facts.yaml to the master's section "
                  "title, or to [] if it has none.")


def header(tex: str) -> str:
    return re.sub(r"\s+", " ", strip_comments(body(tex).split("\\section", 1)[0])).strip()


def macro_args(tex: str, name: str, nargs: int) -> list[list[str]]:
    """Arguments of every \\name{..}{..} call, with nested braces handled."""
    out = []
    for m in re.finditer(rf"\\{name}(?![A-Za-z])", tex):
        i, args = m.end(), []
        while len(args) < nargs:
            while i < len(tex) and tex[i].isspace():
                i += 1
            if i >= len(tex) or tex[i] != "{":
                break
            depth, j = 0, i
            while j < len(tex):
                if tex[j] == "{" and tex[j - 1] != "\\":
                    depth += 1
                elif tex[j] == "}" and tex[j - 1] != "\\":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            args.append(tex[i + 1:j].strip())
            i = j + 1
        if len(args) == nargs:
            out.append(args)
    return out


def entries(section_text: str | None) -> list[str]:
    """Each \\entry{role}{dates}{org}{location} of a section, as one normalized string."""
    return [" | ".join(a) for a in macro_args(section_text or "", "entry", 4)]


def numbers(text: str) -> set[str]:
    return set(NUM_RE.findall(text))


def tokens(text: str) -> list[tuple[str, bool]]:
    """(token, sentence_initial) pairs."""
    out = []
    for m in TOKEN_RE.finditer(text):
        before = text[: m.start()].rstrip()
        initial = before == "" or before[-1] in ".:;|•"
        out.append((m.group(0).strip(".-/"), initial))
    return out


def is_term(tok: str) -> bool:
    return bool(re.search(r"[A-Z0-9+#]", tok[1:] if tok else "") or re.search(r"[0-9+#./]", tok))


# Only these parts of facts.yaml describe the candidate. Preferences and policy (target_levels,
# not_roles, not_skills, answers, apply_policy, ...) must never widen what a resume may claim.
RESUME_FACT_KEYS = ("profile", "education", "experience", "projects", "skills", "achievements", "notes")


def facts_dump(facts: dict | None) -> str:
    facts = facts or {}
    return yaml.safe_dump({k: facts[k] for k in RESUME_FACT_KEYS if k in facts}, allow_unicode=True)


def not_skills(facts: dict) -> list[str]:
    return [str(x).strip() for x in facts.get("not_skills") or [] if str(x).strip()]


# ---------------------------------------------------------------- check
@dataclass
class CheckResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check(master: str, tailored: str, facts_text: str = "",
          protected: list[str] | None = None, forbidden: list[str] | None = None,
          keep_entries: list[str] | None = None) -> CheckResult:
    """Compare a tailored resume's LaTeX source with the master's.
    `forbidden` = facts.yaml not_skills: an error if one appears and isn't already in the master.
    `keep_entries` = sections whose every \\entry must stay, unchanged (default EXPERIENCE)."""
    res = CheckResult()
    protected = protected if protected is not None else ["EDUCATION"]
    keep_entries = keep_entries if keep_entries is not None else ["EXPERIENCE"]
    mb, tb = body(master), body(tailored)

    if header(tailored) != header(master):
        res.errors.append("Header (name/contacts, everything before the first \\section) differs from the master. It must be identical.")
    for name in protected:
        title, err = resolve_section(master, name, "resume_protected_sections")
        if err:
            res.errors.append(err)
        elif section(tailored, title) != section(master, title):
            res.errors.append(f"{title} section differs from the master (or is missing). It must be identical.")

    for name in keep_entries:
        title, err = resolve_section(master, name, "resume_keep_entries")
        if err:
            res.errors.append(err)
            continue
        kept = entries(section(tailored, title))
        for e in entries(section(master, title)):
            if e not in kept:
                res.errors.append(f"{title} entry \"{plain(e).strip()[:80]}\" is missing or changed. Every "
                                  "entry of this section stays as it is in the master; drop bullets instead.")

    n_orig, n_new = len(items(mb)), len(items(tb))
    if n_new > n_orig:
        res.errors.append(f"{n_new} bullets vs {n_orig} in the master. Bullets may be dropped, never added.")

    for u in sorted(urls(tb) - urls(mb)):
        res.errors.append(f"New URL not in the master: {u}")

    src_plain = plain(mb) + " " + facts_text
    new_plain = plain(tb)

    for n in sorted(numbers(new_plain) - numbers(src_plain)):
        res.errors.append(f"Number '{n}' is not in the master resume or facts.yaml")

    # Numbers must stay in the bullet they came from (no moving "40%" into a new claim).
    orig_items = [plain(i) for i in items(mb)]
    for item in items(tb):
        p = plain(item)
        nums = numbers(p)
        if not nums or not orig_items:
            continue
        best = max(orig_items, key=lambda o: overlap(o, p))
        moved = nums - numbers(best)
        if moved:
            res.errors.append(f"Number(s) {sorted(moved)} not in the matching master bullet: \"{p.strip()[:90]}...\"")

    src_vocab = {t.lower() for t, _ in tokens(src_plain)}
    risky_seen, new_terms, new_words = set(), set(), set()
    for tok, initial in tokens(new_plain):
        low = tok.lower()
        if low in src_vocab or NUM_RE.fullmatch(tok):
            continue
        if low in RISKY:
            risky_seen.add(tok)
        elif low in COMMON:
            continue
        elif is_term(tok) or (tok[:1].isupper() and not initial):
            new_terms.add(tok)
        else:
            new_words.add(low)
    for tok in sorted(risky_seen):
        res.errors.append(f"Claim word '{tok}' is not in the master. Leadership/scale/impact claims can't be added.")
    for t in sorted(new_terms):
        res.errors.append(f"Term '{t}' is not in the master resume or facts.yaml (possible invented skill)")
    master_plain = plain(mb)
    for term in forbidden or []:
        pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9+#])", re.I)
        if pat.search(new_plain):
            if pat.search(master_plain):
                res.warnings.append(f"'{term}' is in not_skills but also in the master resume: ask the user which is right")
            else:
                res.errors.append(f"'{term}' is in facts.yaml not_skills: the candidate does not have it")
    if new_words:
        res.warnings.append("New wording to review: " + ", ".join(sorted(new_words)))
    return res


def check_against_master(master_text: str, tailored_text: str, facts: dict) -> CheckResult:
    """The check every tailored resume goes through, with the user's settings from facts.yaml."""
    return check(master_text, tailored_text, facts_dump(facts), protected_sections(facts), not_skills(facts),
                 keep_entry_sections(facts))


# ---------------------------------------------------------------- build
def tectonic() -> str | None:
    return shutil.which("tectonic")


def pdf_pages(pdf: Path) -> int:
    """Page count of a PDF, read from the PDF itself. Raises ResumeError if it can't be read."""
    from pypdf import PdfReader

    try:
        return len(PdfReader(str(pdf)).pages)
    except Exception as e:  # pypdf raises several error types for corrupt files
        raise ResumeError(f"can't read {pdf.name} as a PDF: {e}") from e


MIN_LAST_PAGE_FILL = 0.5


def _text_ys(page) -> list[float]:
    ys: list[float] = []

    def visit(text, cm, tm, _font, _size):
        if text.strip():
            ys.append(tm[4] * cm[1] + tm[5] * cm[3] + cm[5])

    page.extract_text(visitor_text=visit)
    return ys


def last_page_fill(pdf: Path) -> float:
    """How far down the last page the text reaches, 0.0 (empty) to 1.0 (to the bottom margin).
    The text area runs from the highest text line (the top margin) to a bottom margin of the same
    size. Raises ResumeError if the PDF can't be read."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(pdf))
        pages = list(reader.pages)
        first, last = _text_ys(pages[0]), _text_ys(pages[-1])
        height = float(pages[-1].mediabox.height)
    except Exception as e:
        raise ResumeError(f"can't read {pdf.name} as a PDF: {e}") from e
    if not last:
        return 0.0
    top = max(first + last)
    bottom = height - top
    if top <= bottom:
        return 1.0
    return max(0.0, min(1.0, (top - min(last)) / (top - bottom)))


def allowed_pages(n: int) -> list[int]:
    """Page counts the stage and submit checks accept: the target, or one fewer (the fallback)."""
    return [n - 1, n] if n > 1 else [1]


def page_fit(pages: int, n: int, fill: float, fallback: bool = False) -> tuple[bool, str]:
    """(ok, message) for a tailored build of `pages` pages against the target `n`.
    Exactly n pages, and with 2+ pages the last at least MIN_LAST_PAGE_FILL full. With fallback
    (the content can't fill n pages), n-1 pages instead, under the same fill rule."""
    want = n - 1 if fallback else n
    if want < 1:
        return False, "There is no fallback below 1 page. Build without fallback."
    s = "s" if want != 1 else ""
    if pages > want:
        return False, (f"Resume is {pages} pages. It must be exactly {want} page{s}: cut content (drop the "
                       "least relevant bullets or projects) or tighten spacing, then build again.")
    if pages < want:
        hint = ("" if fallback else
                f" If the master has nothing more that is relevant, build with fallback=true for {n - 1} "
                f"page{'s' if n - 1 != 1 else ''} and tell the user." if n > 1 else "")
        return False, (f"Resume is {pages} page{'s' if pages != 1 else ''} but must be {want}: put back the "
                       f"most relevant master bullets or projects that were dropped.{hint}")
    if want > 1 and fill < MIN_LAST_PAGE_FILL:
        hint = (" Or, if the master has nothing more that is relevant, cut to "
                f"{n - 1} page{'s' if n - 1 != 1 else ''} and build with fallback=true." if not fallback else
                " Or cut and tighten it onto fewer pages.")
        return False, (f"The last page is only {fill:.0%} full; it must be at least {MIN_LAST_PAGE_FILL:.0%}. "
                       f"Put back relevant master bullets or projects (never padding or extra space).{hint}")
    if fallback:
        return True, (f"FALLBACK: {want} page{s} instead of the target {n}, because the content doesn't fill "
                      f"{n}. Tell the user.")
    return True, ""


def section_order_warning(tex: str, level: str | None) -> str | None:
    """A note when the section order doesn't match the level: EDUCATION first for a fresher,
    EXPERIENCE first for mid and senior. Not an error: the user may prefer another order."""
    if level not in ("fresher", "mid", "senior"):
        return None
    titles = [t.upper() for t in section_titles(tex)]

    def pos(name: str) -> int | None:
        for cand in (name, *SECTION_ALIASES[name]):
            if cand in titles:
                return titles.index(cand)
        return None

    edu, exp = pos("EDUCATION"), pos("EXPERIENCE")
    if edu is None or exp is None:
        return None
    if level == "fresher" and exp < edu:
        return "For a fresher, EDUCATION usually comes before EXPERIENCE."
    if level != "fresher" and edu < exp:
        return f"For a {level} candidate, EXPERIENCE usually comes before EDUCATION."
    return None


def compile_pdf(tex_path: Path, out_pdf: Path) -> int:
    """Compile with tectonic, move the PDF to out_pdf, return its page count (read from the PDF)."""
    exe = tectonic()
    if not exe:
        raise ResumeError("tectonic not found. Install it (see README: macOS `brew install tectonic`, "
                          "Linux/Windows: https://tectonic-typesetting.github.io/en-US/install.html).")
    build_dir = tex_path.parent / ".build"
    shutil.rmtree(build_dir, ignore_errors=True)
    build_dir.mkdir()
    try:
        r = subprocess.run([exe, "--keep-logs", "--outdir", str(build_dir), str(tex_path)],
                           capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            errs = [l for l in (r.stdout + r.stderr).splitlines() if "error" in l.lower() or l.startswith("!")]
            raise ResumeError("LaTeX compile failed:\n" + "\n".join(errs[-15:] or [r.stderr[-1500:]]))
        shutil.move(str(build_dir / (tex_path.stem + ".pdf")), out_pdf)
        return pdf_pages(out_pdf)
    finally:
        shutil.rmtree(build_dir, ignore_errors=True)


def pdf_name(facts: dict) -> str:
    n = (facts.get("profile") or {}).get("name") or ""
    n = re.sub(r"\W+", "_", str(n)).strip("_")
    return f"{n}_Resume.pdf" if n and n != "Your_Name" else "Resume.pdf"


def master_path(facts: dict) -> Path:
    rel = facts.get("resume_tex") or DEFAULT_RESUME_TEX
    p = Path(str(rel)).expanduser()
    return p if p.is_absolute() else paths.home() / p


def protected_sections(facts: dict) -> list[str]:
    v = facts.get("resume_protected_sections")
    return [str(x) for x in v] if isinstance(v, list) else ["EDUCATION"]


def keep_entry_sections(facts: dict) -> list[str]:
    v = facts.get("resume_keep_entries")
    return [str(x) for x in v] if isinstance(v, list) else ["EXPERIENCE"]


def build_job(job_id: str, check_only: bool = False, fallback: bool = False) -> str:
    facts = config.facts()
    targets = config.targets(required=False)
    n = config.target_pages(facts, targets)
    level = config.experience_profile(targets)["level"]
    master = master_path(facts)
    if not master.exists():
        return f"ERROR: master resume {master} not found. Run /job-pilot:job-search init first."
    master_version = versions.digest(master)
    tex = paths.job_dir(job_id) / "resume.tex"
    if not tex.exists():
        return f"ERROR: {tex} not found. Write the tailored copy of the master there first."
    tex_text = tex.read_text(encoding="utf-8")
    res = check_against_master(master.read_text(encoding="utf-8"), tex_text, facts)
    order = section_order_warning(tex_text, level)
    if order:
        res.warnings.append(order + " Keep the master's section order unless the user asked otherwise.")
    out = [f"WARN  {w}" for w in res.warnings] + [f"ERROR {e}" for e in res.errors]
    if res.errors:
        out.append(f"\nFact-check FAILED ({len(res.errors)} error(s)). No PDF built. Fix the .tex, never the checker.")
        return "\n".join(out)
    out.append("Fact-check passed.")
    if check_only:
        return "\n".join(out)
    pdf = tex.parent / pdf_name(facts)
    # Remove the outputs of earlier builds first, so a stale PDF never sits next to a source that
    # no longer fits.
    for old in [pdf, *tex.parent.glob(f"{pdf.stem}_DRAFT_*pages.pdf")]:
        old.unlink(missing_ok=True)
    tmp = tex.parent / f"{pdf.stem}.building.pdf"
    try:
        pages = compile_pdf(tex, tmp)
        fill = last_page_fill(tmp)
    except ResumeError:
        tmp.unlink(missing_ok=True)
        raise
    ok, msg = page_fit(pages, n, fill, fallback)
    s = "s" if pages != 1 else ""
    if ok:
        tmp.replace(pdf)
        versions.note(job_id, "built", pdf, master_version)
        out.append(f"Built {pdf} ({pages} page{s})" + (f". Last page {fill:.0%} full." if pages > 1 else ""))
        if msg:
            out.append(msg)
        return "\n".join(out)
    draft = tex.parent / f"{pdf.stem}_DRAFT_{pages}pages.pdf"
    tmp.replace(draft)
    out.append(f"ERROR {msg}")
    out.append(f"\nBuild FAILED. No resume PDF was made; the draft is {draft.name}, for reference only. "
               "Do not mark the job prepared.")
    return "\n".join(out)


def validate_master_source(tex: str, keep: list[str] | None = None,
                           protected: list[str] | None = None) -> list[str]:
    """Structure the fact-checker relies on. `keep` = keep-entry sections (default EXPERIENCE) and
    `protected` = protected sections (default EDUCATION): each must exist in the master (an exact
    title, or one alias), and each keep-entry section must write its jobs as \\entry. Otherwise the
    checks on those sections could not run."""
    errs = []
    try:
        b = body(tex)
    except ResumeError as e:
        return [str(e)]
    if "\\section" not in b:
        errs.append("No \\section found: the header must be followed by sections.")
    if not header(tex):
        errs.append("Empty header: put the name and contacts before the first \\section.")
    if not items(b):
        errs.append("No \\item bullets found inside itemize.")
    for name in protected if protected is not None else ["EDUCATION"]:
        _, err = resolve_section(tex, name, "resume_protected_sections")
        if err:
            errs.append(err)
    for name in keep if keep is not None else ["EXPERIENCE"]:
        title, err = resolve_section(tex, name, "resume_keep_entries")
        if err:
            errs.append(err)
        elif not entries(section(tex, title)):
            errs.append(f"The {title} section has no \\entry{{Role}}{{Dates}}{{Organization}}{{Location}} lines. "
                        "Write each job with \\entry, as in the template.")
    return errs


# Parts of facts.yaml whose URLs must all be links in the master (not `notes`: a true fact there
# may not be on the resume).
LINK_FACT_KEYS = ("profile", "education", "experience", "projects", "achievements", "coding_profiles", "links")
URL_KEYS = {"url", "website", "linkedin", "github", "gitlab", "portfolio", "homepage", "blog", "demo", "repo"}
GENERIC_ANCHORS = {"link", "links", "here", "url", "click", "click here", "this", "site", "web"}
DOMAIN_RE = re.compile(r"^(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?$", re.I)


def norm_url(u: str) -> str:
    """A URL without scheme, www., trailing slash or case, for comparing facts.yaml with a PDF."""
    u = re.sub(r"^(?:https?://|mailto:)", "", str(u).strip(), flags=re.I)
    return re.sub(r"^www\.", "", u, flags=re.I).rstrip("/").lower()


def fact_urls(facts: dict) -> list[str]:
    """Every URL in the candidate's facts, and nothing that only looks like one (Vue.js, a.handle):
    - any http(s):// in any text;
    - a bare domain (github.com/you) directly under a url key (url, github, website, ...);
    - a bare domain with a path, in a list or value under a key with "link" or "url" in its name,
      or a value of coding_profiles / links.
    A key's meaning isn't passed down into a nested dict: there only that dict's own keys count."""
    found: list[str] = []

    def kind(k: str) -> int:
        k = k.lower()
        return 2 if k in URL_KEYS else 1 if ("link" in k or "url" in k) else 0

    def walk(v, level: int) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, kind(str(k)))
        elif isinstance(v, list):
            for x in v:
                walk(x, level)
        elif isinstance(v, str):
            t = v.strip()
            if re.match(r"https?://", t, re.I) or (
                    DOMAIN_RE.match(t) and (level == 2 or (level == 1 and "/" in t))):
                found.append(t)
            else:
                found.extend(m.rstrip(".,;)") for m in re.findall(r"https?://\S+", t))

    for key in LINK_FACT_KEYS:
        v = facts.get(key)
        if key in ("coding_profiles", "links") and isinstance(v, dict):
            for k, x in v.items():
                walk(x, max(kind(str(k)), 1))
        else:
            walk(v, 1 if key in ("coding_profiles", "links") else 0)
    out, seen = [], set()
    for u in found:
        if norm_url(u) not in seen:
            seen.add(norm_url(u))
            out.append(u)
    return out


def link_report(facts: dict, links: list[tuple[str, str, str]], tex: str) -> tuple[list[str], list[str], list[str]]:
    """(errors, warnings, table) for the links of a built master.
    ERROR: a facts.yaml URL that isn't a link in the PDF. WARN: a link whose every anchor is tiny or
    generic ("link", "here"), and hidelinks (links drawn like plain text)."""
    errors, warnings = [], []
    anchors: dict[str, list[str]] = {}
    for anchor, url, _ in links:
        anchors.setdefault(norm_url(url), []).append(anchor)
    for u in fact_urls(facts):
        if norm_url(u) not in anchors:
            errors.append(f"facts.yaml URL {u} is not a link in the PDF. Put it in \\href{{{u}}}{{...}} on visible text.")
    for url, texts in anchors.items():
        named = [t for t in texts if t]
        if named and all(len(t) <= 4 or t.lower() in GENERIC_ANCHORS for t in named):
            warnings.append(f"The link to {url} sits only on \"{named[0]}\", which is hard to see. Link a name "
                            "(the project, company or profile) instead.")
    try:
        preamble = strip_comments(tex).split("\\begin{document}")[0]
    except Exception:
        preamble = ""
    if "hidelinks" in preamble:
        warnings.append("The preamble uses hidelinks, so links look like plain text. Use the template's colorlinks.")
    table, seen = [], set()
    for anchor, url, _ in links:
        if (anchor, url) not in seen:
            seen.add((anchor, url))
            table.append(f'  "{anchor}" -> {url}' if anchor else f"  (no text found) -> {url}")
    return errors, warnings, table


def source_pages(facts: dict) -> int | None:
    """Page count of facts.yaml `resume_source` (the resume init started from), if it is a readable PDF."""
    src = facts.get("resume_source")
    if not src:
        return None
    p = Path(str(src)).expanduser()
    p = p if p.is_absolute() else paths.home() / p
    if p.suffix.lower() != ".pdf" or not p.exists():
        return None
    try:
        return pdf_pages(p)
    except ResumeError:
        return None


def build_master(approved: bool = False) -> str:
    """Compile resume/master.draft.tex (or the master if there is no draft) for the user to review.
    The master may be longer than a tailored resume: it holds everything, and each tailored resume
    picks what fills its target page count for its job. No fact-check: the master is the source of truth. With approved=True (only after the user has
    seen the PDF and said yes), the draft becomes the master; an older master is kept as a backup."""
    facts = config.facts(required=False)
    master = master_path(facts)
    draft = master.parent / DRAFT_NAME
    src = draft if draft.exists() else master
    if not src.exists():
        return (f"ERROR: neither {draft} nor {master} exists. Write the converted resume to {draft} "
                "first (start from the plugin's templates/resume_template.tex).")
    problems = validate_master_source(src.read_text(encoding="utf-8"), keep_entry_sections(facts),
                                      protected_sections(facts))
    if problems:
        return "ERROR: " + " ".join(problems)
    pdf = src.with_suffix(".pdf")
    pages = compile_pdf(src, pdf)
    out = [f"Built {pdf} ({pages} page{'s' if pages != 1 else ''}) from {src.name}. Not fact-checked (master mode)."]
    order = section_order_warning(src.read_text(encoding="utf-8"), config.experience_profile()["level"])
    if order:
        out.append(f"WARN  {order} Reorder the sections unless the user prefers this order.")
    n_src = source_pages(facts)
    if n_src is not None and pages > n_src:
        out.append(f"WARN  The master is {pages} pages but the source resume was {n_src}. The content is the same, "
                   "so this is layout: tighten the preamble (margins, spacing, font size) before showing it to "
                   "the user. Don't cut content.")
    elif pages != 1:
        known = f" (the source resume was {n_src})" if n_src is not None else ""
        out.append(f"The master is {pages} pages{known}. A master may be longer than the source resume only "
                   "because it holds more content, not because of looser layout. Compare it with the user's "
                   "original resume." + ("" if n_src is not None else
                                         " Set resume_source in facts.yaml to that file so this is checked."))
    try:
        _, links = pdf_links(pdf)
    except Exception as e:
        raise ResumeError(f"can't read the links of {pdf.name}: {e}") from e
    link_errors, link_warnings, table = link_report(facts, links, src.read_text(encoding="utf-8"))
    out += [f"WARN  {w}" for w in link_warnings] + [f"ERROR {e}" for e in link_errors]
    out += ["Links in the PDF (anchor -> URL). Check each one before showing the PDF:"] + (table or ["  (none)"])
    if link_errors:
        out.append("Fix the ERROR lines in the .tex and build again. "
                   + ("Not saved as the master." if approved else "Don't show this draft to the user yet."))
        return "\n".join(out)
    if not approved:
        if src == draft:
            out.append("Show this PDF to the user. Only after they approve it, call build_resume(master=true, "
                       "approved=true) to save it as the master.")
        return "\n".join(out)
    if src == master:
        out.append(f"{master} is already the master.")
        return "\n".join(out)
    if master.exists():
        backup = master.with_name(f"{master.stem}.{time.strftime('%Y%m%d-%H%M%S')}.bak.tex")
        shutil.copy2(master, backup)
        out.append(f"Previous master kept as {backup.name}.")
    draft.replace(master)
    pdf.replace(master.with_suffix(".pdf"))
    out.append(f"Saved as master: {master}. Tailored resumes are now fact-checked against it.")
    return "\n".join(out)


# ---------------------------------------------------------------- extraction
LINKS_NOTE = ("Each link: the text it sits on -> its URL. Link text such as \"link\" or \"GitHub\" hides "
              "the URL, so record every URL here in facts.yaml and the master resume.")


def _link_lines(links: list[tuple[str, str, str]]) -> list[str]:
    """(anchor, url, context) -> report lines, one link per line, duplicates dropped."""
    out, seen = [], set()
    for anchor, url, ctx in links:
        if (anchor, url) in seen:
            continue
        seen.add((anchor, url))
        line = f'- "{anchor}" -> {url}' if anchor else f"- {url}"
        if ctx and ctx != anchor:
            line += f'   (on the line: "{ctx}")'
        out.append(line)
    return (["", "[links]", LINKS_NOTE] + out) if out else []


def _pdf_link(a, chunks: list[tuple[float, float, str]]) -> list[tuple[str, str, str]]:
    """A link annotation as (anchor text, URL, its line), or [] if it isn't a web link."""
    uri = (a.get("/A") or {}).get("/URI") if a.get("/Subtype") == "/Link" else None
    if not uri:
        return []
    r = [float(v) for v in a["/Rect"]]
    x1, x2 = sorted((r[0], r[2]))
    y1, y2 = sorted((r[1], r[3]))
    tol = 3
    inside = [t for x, y, t in chunks if x1 - tol <= x <= x2 + tol and y1 - tol <= y <= y2 + tol]
    line = [(x, t) for x, y, t in chunks if y1 - tol <= y <= y2 + tol]
    ctx = " ".join("".join(t for _, t in sorted(line)).split())
    return [(" ".join("".join(inside).split()), str(uri), ctx[:120])]


def pdf_links(p: Path) -> tuple[list[str], list[tuple[str, str, str]]]:
    """(each page's text, every web link as (anchor text, URL, its line)). Raises on an unreadable PDF."""
    from pypdf import PdfReader

    reader = PdfReader(str(p))
    pages_text, links = [], []
    for page in reader.pages:
        chunks: list[tuple[float, float, str]] = []

        def visit(text, cm, tm, _font, _size, chunks=chunks):
            if text.strip():
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                chunks.append((x, y, text))

        pages_text.append(page.extract_text(visitor_text=visit) or "")
        for annot in page.get("/Annots") or []:
            try:  # one odd annotation must not lose every other link
                links += _pdf_link(annot.get_object(), chunks)
            except Exception:
                continue
    return pages_text, links


def extract_pdf(p: Path) -> str:
    """The PDF's text plus every link with the text it sits on. Link targets are invisible in the
    rendered text (and to the Read tool), so this is the only place they show up."""
    try:
        pages_text, links = pdf_links(p)
    except Exception as e:  # corrupt, encrypted or not really a PDF
        return (f"ERROR: can't read {p.name} as a PDF ({e}). Read it with the Read tool instead, and ask "
                "the user for the URLs behind any link text.")
    text = "\n".join(pages_text).strip()
    if not text:
        return (f"{p.name} has no extractable text (probably a scanned image). Read it with the Read tool."
                + "\n".join(_link_lines(links)))
    out = [f"{p.name}: {len(pages_text)} page(s). Also read the PDF with the Read tool to see the layout.", "",
           text] + _link_lines(links)
    return "\n".join(out)


def _docx_links(d) -> list[str]:
    """Every hyperlink in a DOCX with the text it sits on, plus any link the paragraphs don't show."""
    paras = list(d.paragraphs) + [p for t in d.tables for row in t.rows for c in row.cells for p in c.paragraphs]
    links, seen_urls = [], set()
    for para in paras:
        for h in getattr(para, "hyperlinks", []):
            url = h.url
            if url:
                links.append((" ".join(h.text.split()), url, " ".join(para.text.split())[:120]))
                seen_urls.add(url)
    for r in d.part.rels.values():  # e.g. links in headers or text boxes
        if "hyperlink" in r.reltype and r.is_external and r.target_ref not in seen_urls:
            links.append(("", r.target_ref, ""))
    return _link_lines(links)


def extract_text(path: str) -> str:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = paths.home() / p
    if not p.exists():
        return f"ERROR: {p} not found."
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(p)
    if suffix in {".tex", ".txt", ".md"}:
        return p.read_text(encoding="utf-8", errors="replace")
    if suffix == ".docx":
        import docx  # python-docx

        d = docx.Document(str(p))
        lines: list[str] = []
        for para in d.paragraphs:
            t = para.text.strip()
            if not t:
                continue
            style = (para.style.name or "").lower() if para.style is not None else ""
            if "list" in style:
                t = "- " + t
            elif style.startswith("heading") or style == "title":
                t = "## " + t
            lines.append(t)
        for ti, table in enumerate(d.tables, 1):
            lines.append(f"\n[table {ti}]")
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells]
                lines.append(" | ".join(c for c in cells if c))
        lines += _docx_links(d)
        return "\n".join(lines) or "(no text found in the document)"
    if suffix == ".doc":
        return "ERROR: old .doc files aren't supported. Save it as .docx or PDF and try again."
    return f"ERROR: unsupported file type {suffix!r}. Use .pdf (read it directly), .docx or .tex."
