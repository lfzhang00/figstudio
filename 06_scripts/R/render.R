#!/usr/bin/env Rscript
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2) stop("Usage: render.R ROOT REQUEST.json")
Sys.setenv(FIGSTUDIO_ROOT = normalizePath(args[1]))
source(file.path(args[1], "06_scripts", "R", "figstudio.R"))
request <- jsonlite::read_json(args[2], simplifyVector = FALSE)
style <- request$style
if (identical(request$action, "compose")) {
  plots <- lapply(request$panels, function(panel) {
    records <- .studio_records_frame(panel$records)
    .studio_build(panel$type, records, panel$options, style)
  })
  ncol <- if (is.null(request$ncol)) 2 else request$ncol
  p <- studio_compose(plots, ncol = ncol, profile = request$profile, style = style,
    guides = if (is.null(request$guides)) "keep" else request$guides)
} else {
  records <- .studio_records_frame(request$records)
  p <- .studio_build(request$type, records, request$options, style)
}
studio_save(p, request$out, width_mm = request$width_mm, height_mm = request$height_mm,
         profile = request$profile, overwrite = isTRUE(request$overwrite), style = style,
         metadata = request$metadata,
         source_data = if (identical(request$action, "compose")) NULL else records,
         panel_sources = if (identical(request$action, "compose")) lapply(request$panels, function(x) .studio_records_frame(x$records)) else NULL,
         run_audit = FALSE,
         alignment_exemptions = if (is.null(request$alignment_exemptions)) list() else request$alignment_exemptions)
