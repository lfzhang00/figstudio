# Project-local patchwork measurement adapter. The original vendored helper is
# preserved in qa_tools/panel_alignment.R. Measure the actual rendered panel
# viewports, not unresolved gtable `null` units, and use a Cairo probe device
# before building the gtable so font metrics match the final Cairo PDF export.

.studio_alignment_adapter_file <- tryCatch(normalizePath(sys.frame(1)$ofile), error = function(e) "")
.studio_alignment_adapter_root <- if (nzchar(.studio_alignment_adapter_file)) {
  dirname(dirname(dirname(.studio_alignment_adapter_file)))
} else if (exists(".studio_root", inherits = TRUE)) {
  get(".studio_root", inherits = TRUE)
} else getwd()

.studio_alignment_groups <- function(groups) {
  if (is.null(groups)) return(NULL)
  lapply(groups, function(group) as.character(unlist(group, use.names = FALSE)))
}

.studio_alignment_seek <- function(parent, name) {
  grid::upViewport(0)
  parts <- strsplit(paste(parent, name, sep = "::"), "::", fixed = TRUE)[[1]]
  parts <- parts[parts != "ROOT" & nzchar(parts)]
  grid::seekViewport(do.call(grid::vpPath, as.list(parts)))
}

write_patchwork_panel_layout <- function(
  plot, manifest_path, width_in, height_in, panel_ids = NULL,
  row_groups = NULL, column_groups = NULL, exemptions = list(), font_family = "Arial"
) {
  for (package in c("patchwork", "grid", "jsonlite")) {
    if (!requireNamespace(package, quietly = TRUE)) stop(sprintf("Package '%s' is required", package), call. = FALSE)
  }
  if (length(width_in) != 1 || length(height_in) != 1 ||
      any(!is.finite(c(width_in, height_in))) || min(width_in, height_in) <= 0) {
    stop("width_in and height_in must be positive finite numbers", call. = FALSE)
  }
  probe_path <- tempfile(fileext = ".pdf")
  grDevices::cairo_pdf(probe_path, width = width_in, height = height_in, family = font_family)
  probe_device <- grDevices::dev.cur()
  on.exit({
    if (probe_device %in% grDevices::dev.list()) grDevices::dev.off(probe_device)
    unlink(probe_path)
  }, add = TRUE)

  # Gtable construction itself can query font metrics: it must occur after the
  # matching Cairo device is active, not before opening that device.
  grob <- patchwork::patchworkGrob(plot)
  grid::grid.newpage()
  grid::grid.draw(grob)
  grid::grid.force()
  listing <- grid::grid.ls(viewports = TRUE, grobs = FALSE, recursive = TRUE, print = FALSE)
  rows <- data.frame(name = listing$name, parent = listing$vpPath, stringsAsFactors = FALSE)
  rows <- rows[grepl("^panel(?:-[0-9]+)*\\.[0-9]+-[0-9]+-[0-9]+-[0-9]+$", rows$name, perl = TRUE), , drop = FALSE]
  rows <- unique(rows)
  if (nrow(rows) < 2) stop("At least two rendered plot-area viewports are required", call. = FALSE)

  measured <- lapply(seq_len(nrow(rows)), function(i) {
    .studio_alignment_seek(rows$parent[i], rows$name[i])
    location <- grid::deviceLoc(grid::unit(c(0, 1), "npc"), grid::unit(c(0, 1), "npc"), valueOnly = TRUE)
    box <- c(min(location$x), min(location$y), max(location$x), max(location$y)) * 72
    if (any(!is.finite(box)) || box[3] <= box[1] || box[4] <= box[2]) {
      stop(sprintf("Nonpositive rendered panel dimensions: %s", rows$name[i]), call. = FALSE)
    }
    cells <- as.integer(strsplit(sub("^.*\\.", "", rows$name[i]), "-", fixed = TRUE)[[1]])
    list(bbox_pt = unname(box), viewport = paste(rows$parent[i], rows$name[i], sep = "::"),
         grid_id = rows$parent[i], row_start = cells[1] - 1L, row_stop = cells[3],
         col_start = cells[2] - 1L, col_stop = cells[4])
  })
  # Read panels top-to-bottom, left-to-right; stable ids do not depend on the
  # traversal order of nested viewports.
  order_index <- order(-vapply(measured, function(p) p$bbox_pt[4], numeric(1)),
                       vapply(measured, function(p) p$bbox_pt[1], numeric(1)))
  measured <- measured[order_index]
  if (is.null(panel_ids)) panel_ids <- vapply(seq_along(measured), function(i) {
    if (i <= length(letters)) letters[i] else paste0("panel-", i)
  }, character(1))
  panel_ids <- as.character(panel_ids)
  if (length(panel_ids) != length(measured) || anyDuplicated(panel_ids) || any(!nzchar(panel_ids))) {
    stop("panel_ids must uniquely identify each rendered plot-area viewport", call. = FALSE)
  }
  panels <- lapply(seq_along(measured), function(i) c(list(id = panel_ids[i]), measured[[i]]))
  manifest <- list(schema_version = 1L, backend = "r-patchwork",
                   figure = list(width_pt = width_in * 72, height_pt = height_in * 72),
                   panels = panels, exemptions = exemptions,
                   measurement = list(adapter = "cairo-rendered-viewport-v1", font_family = font_family,
                     units = "PDF physical points (inches times 72)",
                     method = "deviceLoc on each forced rendered panel viewport; no conversion of unresolved null units",
                     panel_labels = "Panel-label ink anchors require separate visual review; not inferred from the panel rectangle",
                     nested_layout = "Within-grid comparisons inferred from true gtable cells; cross-grid comparisons require explicit row_groups/column_groups"))
  normalized_rows <- .studio_alignment_groups(row_groups)
  normalized_columns <- .studio_alignment_groups(column_groups)
  if (!is.null(normalized_rows)) manifest$row_groups <- normalized_rows
  if (!is.null(normalized_columns)) manifest$column_groups <- normalized_columns
  dir.create(dirname(manifest_path), recursive = TRUE, showWarnings = FALSE)
  tmp <- tempfile(pattern = ".panel-layout-", tmpdir = dirname(manifest_path), fileext = ".json")
  jsonlite::write_json(manifest, tmp, auto_unbox = TRUE, pretty = TRUE, digits = NA)
  if (!file.rename(tmp, manifest_path)) {
    unlink(tmp)
    stop("Could not activate the measured alignment manifest", call. = FALSE)
  }
  invisible(manifest)
}

require_patchwork_panel_alignment <- function(
  plot, manifest_path, report_path, width_in, height_in, panel_ids = NULL,
  row_groups = NULL, column_groups = NULL, exemptions = list(),
  audit_script = file.path(.studio_alignment_adapter_root, "06_scripts", "qa_tools", "audit_panel_alignment.py"),
  python = Sys.which("python"), overlay_svg = NULL, tolerance_pt = 1.5,
  gutter_tolerance_pt = 1.5, strict = TRUE, font_family = "Arial"
) {
  if (!nzchar(python)) stop("Python is required for the JSON geometry audit", call. = FALSE)
  if (!file.exists(audit_script)) stop(sprintf("Alignment auditor not found: %s", audit_script), call. = FALSE)
  write_patchwork_panel_layout(plot, manifest_path, width_in, height_in, panel_ids,
                              row_groups, column_groups, exemptions, font_family)
  args <- c(shQuote(audit_script), shQuote(manifest_path), "--json-out", shQuote(report_path),
            "--tolerance-pt", format(tolerance_pt, scientific = FALSE),
            "--gutter-tolerance-pt", format(gutter_tolerance_pt, scientific = FALSE))
  if (!is.null(overlay_svg)) args <- c(args, "--overlay-svg", shQuote(overlay_svg))
  if (isTRUE(strict)) args <- c(args, "--strict")
  output <- suppressWarnings(system2(python, args, stdout = TRUE, stderr = TRUE))
  status <- attr(output, "status")
  if (is.null(status)) status <- 0L
  if (length(output)) message(paste(output, collapse = "\n"))
  if (status != 0L) stop(sprintf("Panel alignment gate failed with exit code %d; inspect %s", status, report_path), call. = FALSE)
  invisible(jsonlite::read_json(report_path, simplifyVector = TRUE))
}
