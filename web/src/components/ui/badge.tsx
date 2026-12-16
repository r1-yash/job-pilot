import * as React from"react"
import { cva, type VariantProps } from"class-variance-authority"
import { cn } from"cn"
import { Slot } from"radix-ui"

const badgeVariants = cva(
 "inline-flex w-fit shrink-0 items-center justify-center gap-1 overflow-hidden rounded-sm border px-2 py-0.5 text-[0.8125rem] font-medium whitespace-nowrap transition-colors focus-visible:border-ring aria-invalid:border-destructive [&>svg]:pointer-events-none [&>svg]:size-3",
  {
    variants: {
      variant: {
        plain:"border-border text-muted-foreground",
        strong:"border-input font-semibold text-foreground",
      },
    },
    defaultVariants: {
      variant:"plain",
    },
  }
)

function Badge({
  className,
  variant ="plain",
  asChild = false,
  ...props
}: React.ComponentProps<"span"> &
  VariantProps<typeof badgeVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot.Root :"span"

  return (
    <Comp
      data-slot="badge"
      data-variant={variant}
      className={cn(badgeVariants({ variant }), className)}
      {...props}
    />
  )
}

export { Badge, badgeVariants }
