import type * as React from "react"
import { cn } from "cn"

// shadcn/ui's sidebar, only the parts this page uses. It never collapses; phones get the bar in shell.tsx instead.
export function Sidebar({ className, ...props }: React.ComponentProps<"aside">) {
  return (
    <aside
      data-slot="sidebar"
      className={cn("sticky top-0 hidden h-dvh w-64 shrink-0 flex-col p-3 md:flex", className)}
      {...props}
    />
  )
}
export function SidebarHeader({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="sidebar-header" className={cn("flex flex-col gap-2 p-2", className)} {...props} />
}
export function SidebarContent({ className, ...props }: React.ComponentProps<"nav">) {
  return <nav data-slot="sidebar-content" className={cn("flex min-h-0 flex-1 flex-col gap-2 overflow-auto p-1", className)} {...props} />
}
export function SidebarFooter({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="sidebar-footer" className={cn("flex flex-col gap-2", className)} {...props} />
}
export function SidebarMenu({ className, ...props }: React.ComponentProps<"ul">) {
  return <ul data-slot="sidebar-menu" className={cn("flex w-full min-w-0 flex-col gap-1", className)} {...props} />
}
export function SidebarMenuItem({ className, ...props }: React.ComponentProps<"li">) {
  return <li data-slot="sidebar-menu-item" className={cn("group/menu-item relative", className)} {...props} />
}
export function SidebarMenuButton({ className, ...props }: React.ComponentProps<"button">) {
  return (
    <button
      type="button"
      data-slot="sidebar-menu-button"
      className={cn(
        "relative flex h-10 w-full items-center gap-3 rounded-md px-3 text-left text-sm font-medium text-muted-foreground transition-colors hover:text-foreground aria-[current]:text-foreground [&>svg]:size-[18px] [&>svg]:shrink-0",
        className
      )}
      {...props}
    />
  )
}
export function SidebarMenuBadge({ className, ...props }: React.ComponentProps<"span">) {
  return (
    <span
      data-slot="sidebar-menu-badge"
      className={cn("ml-auto flex h-5 min-w-5 items-center justify-center rounded-sm bg-muted px-1.5 text-xs font-semibold", className)}
      {...props}
    />
  )
}
