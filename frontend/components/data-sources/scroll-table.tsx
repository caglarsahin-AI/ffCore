"use client";

import type * as React from "react";

import { cn } from "@/lib/utils";

// A wide table on a phone scrolls sideways; the scrolling box is a named region a keyboard can
// focus and scroll (axe scrollable-region-focusable, WCAG 2.1.1). Same look as ui/table's Table.
export function ScrollTable({ label, className, ...props }: React.ComponentProps<"table"> & { label: string }) {
  return (
    <div
      data-slot="table-container"
      role="region"
      aria-label={label}
      tabIndex={0}
      className="relative w-full overflow-x-auto rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      <table data-slot="table" className={cn("w-full caption-bottom text-sm", className)} {...props} />
    </div>
  );
}
