# Reusable R figures. Statistics and intervals are supplied, never inferred.
suppressPackageStartupMessages(library(ggplot2))

.studio_root <- local({
  root <- Sys.getenv("FIGSTUDIO_ROOT", "")
  if (!nzchar(root)) {
    src <- tryCatch(sys.frame(1)$ofile, error = function(e) NULL)
    if (is.null(src)) stop("Set FIGSTUDIO_ROOT before sourcing the library")
    root <- file.path(dirname(normalizePath(src)), "..", "..")
  }
  normalizePath(root, mustWork = TRUE)
})

.studio_merge <- function(a, b) {
  for (key in names(b)) {
    if (is.list(a[[key]]) && is.list(b[[key]]) && !is.null(names(b[[key]]))) {
      a[[key]] <- .studio_merge(a[[key]], b[[key]])
    } else a[key] <- list(b[[key]])
  }
  a
}

.studio_python <- function() {
  x <- Sys.getenv("FIGSTUDIO_PYTHON", "")
  if (nzchar(x)) return(x)
  local <- file.path(.studio_root, "09_docs", "runtime.local.json")
  if (file.exists(local)) {
    x <- jsonlite::read_json(local)$python
    if (!is.null(x) && file.exists(x)) return(x)
  }
  candidate <- file.path(path.expand("~"), "miniconda3", "envs", "py3.11", "bin", "python")
  if (file.exists(candidate)) return(candidate)
  x <- Sys.which("python3")
  if (!nzchar(x)) stop("Python is required for shared input validation")
  x
}

studio_style <- function(profile = "main", family = NULL) {
  if (!profile %in% c("main", "supplementary")) stop("Choose main or supplementary explicitly")
  folder <- file.path(.studio_root, "10_resources", "styles")
  x <- .studio_merge(yaml::read_yaml(file.path(folder, "style.base.yaml")),
                  yaml::read_yaml(file.path(folder, paste0("style.", profile, ".yaml"))))
  if (!is.null(family)) {
    if (!family %in% names(x$families)) stop("Unknown style family")
    x <- .studio_merge(x, x$families[[family]])
    x$family <- family
  }
  x
}

studio_theme <- function(profile = "main", family = NULL, style = NULL) {
  if (is.null(style)) style <- studio_style(profile, family)
  t <- style$typography
  c <- style$colors
  theme_classic(base_size = t$base_pt, base_family = t$family) +
    theme(
      text = element_text(colour = c$text),
      axis.text = element_text(size = t$tick_pt, colour = c$text),
      axis.title = element_text(size = t$axis_pt),
      axis.title.x = element_text(margin = margin(t = 4)),
      axis.title.y = element_text(margin = margin(r = 4)),
      axis.line = element_line(colour = c$axis, linewidth = style$marks$axis_width_mm),
      axis.ticks = element_line(colour = c$axis, linewidth = style$marks$axis_width_mm),
      axis.ticks.length = grid::unit(1, "mm"),
      panel.background = element_rect(fill = c$panel_background, colour = NA),
      plot.background = element_rect(fill = c$background, colour = NA),
      panel.grid = element_blank(),
      legend.background = element_rect(fill = c$background, colour = NA),
      legend.key = element_rect(fill = c$background, colour = NA),
      legend.position = "top",
      legend.title = element_text(size = t$legend_pt),
      legend.text = element_text(size = t$legend_pt),
      legend.key.size = grid::unit(3, "mm"),
      legend.margin = margin(0, 0, 2, 0, "mm"),
      strip.background = element_blank(),
      strip.text = element_text(size = t$axis_pt, face = "bold"),
      plot.title = element_text(size = t$title_pt, face = "bold", hjust = 0),
      plot.subtitle = element_text(size = t$base_pt, hjust = 0),
      plot.caption = element_text(size = t$caption_pt, hjust = 0, colour = c$muted),
      plot.tag = element_text(size = t$panel_pt, face = "bold"),
      plot.tag.position = "topleft",
      plot.margin = margin(3, 3, 3, 3, "mm"),
      panel.spacing = grid::unit(style$layout$gap_mm, "mm")
    )
}

studio_palette <- function(profile = "main", family = NULL) {
  unlist(studio_style(profile, family)$colors$categorical, use.names = FALSE)
}

.studio_records_frame <- function(records) {
  # Construct columns directly: do not round numeric values through toJSON.
  keys <- unique(unlist(lapply(records, names), use.names = FALSE))
  columns <- lapply(keys, function(key) {
    unlist(lapply(records, function(row) if (is.null(row[[key]])) NA else row[[key]]), use.names = FALSE)
  })
  names(columns) <- keys
  as.data.frame(columns, stringsAsFactors = FALSE, check.names = FALSE)
}

.studio_write_csv <- function(data, path) {
  # Seventeen significant digits allow numeric double values to round-trip.
  numeric <- vapply(data, is.numeric, logical(1))
  data[numeric] <- lapply(data[numeric], function(x) {
    out <- formatC(x, digits = 17, format = "g")
    out[is.na(x)] <- ""
    out
  })
  utils::write.csv(data, path, row.names = FALSE, na = "")
}

.studio_options <- function(options, key, default = NULL) {
  if (is.null(options[[key]])) default else options[[key]]
}

.studio_scales <- function(plot, groups, style, options) {
  groups <- unique(as.character(groups))
  if (!is.null(options$group_order)) groups <- unlist(options$group_order)
  values <- unlist(options$group_colors)
  if (is.null(values)) {
    palette <- unlist(style$colors$categorical)
    if (length(groups) > length(palette)) stop("Too many groups: supply explicit group_colors")
    values <- stats::setNames(palette[seq_along(groups)], groups)
  } else if (!setequal(names(values), groups)) stop("group_colors must cover every group exactly")
  plot + scale_colour_manual(values = values, breaks = groups, drop = FALSE) +
    scale_fill_manual(values = values, breaks = groups, drop = FALSE)
}

.studio_build <- function(type, data, options, style) {
  d <- data
  m <- style$marks
  c <- style$colors
  op <- function(key, default = NULL) .studio_options(options, key, default)
  if (!"group" %in% names(d)) d$group <- "All"
  d$group <- factor(d$group, levels = unlist(op("group_order", unique(d$group))))
  show_groups <- nlevels(d$group) > 1
  if (type == "forest") {
    d$.row <- rev(seq_len(nrow(d)))
    p <- ggplot(d, aes(y = .row))
    if (isTRUE(style$forest$row_bands)) {
      bands <- d[seq_len(nrow(d)) %% 2 == 1, , drop = FALSE]
      p <- p + geom_rect(data = bands, aes(xmin = if (op("x_scale") == "log10") 0 else -Inf, xmax = Inf, ymin = .row - .5, ymax = .row + .5),
                         fill = c$row_band, colour = NA, inherit.aes = FALSE)
    }
    p <- p + geom_vline(xintercept = op("null"), linetype = "dashed", linewidth = m$reference_width_mm, colour = c$reference) +
      geom_errorbar(aes(xmin = lower, xmax = upper, colour = group), orientation = "y", width = .14, linewidth = m$interval_width_mm) +
      geom_point(aes(x = estimate, colour = group), shape = style$forest$point_shape, size = m$point_mm) +
      scale_y_continuous(breaks = d$.row, labels = d$label, expand = expansion(add = .65)) +
      labs(x = op("x_label", op("effect_type")), y = NULL, colour = NULL)
    if (op("x_scale") == "log10") p <- p + scale_x_log10()
    p <- .studio_scales(p, d$group, style, options)
    if (!show_groups) p <- p + guides(colour = "none", fill = "none")
  } else if (type == "scatter") {
    p <- ggplot(d, aes(x, y, colour = group)) +
      geom_point(size = m$point_mm * .65, alpha = m$point_alpha) +
      labs(x = op("x_label", "x"), y = op("y_label", "y"), colour = NULL)
    p <- .studio_scales(p, d$group, style, options)
    if (!show_groups) p <- p + guides(colour = "none", fill = "none")
  } else if (type == "heatmap") {
    rows <- unlist(op("row_order", unique(d$row)))
    columns <- unlist(op("column_order", unique(d$column)))
    if (identical(op("missing_policy", "error"), "show")) {
      full <- expand.grid(row = rows, column = columns, stringsAsFactors = FALSE)
      d <- merge(full, d[, c("row", "column", "value")], by = c("row", "column"), all.x = TRUE, sort = FALSE)
    }
    d$row <- factor(d$row, levels = rev(rows))
    d$column <- factor(d$column, levels = columns)
    p <- ggplot(d, aes(column, row, fill = value)) +
      geom_tile(colour = c$background, linewidth = .15) +
      labs(x = NULL, y = NULL, fill = op("value_label"))
    if (!is.null(op("center"))) {
      limit <- max(abs(data$value - op("center")))
      if (limit == 0) limit <- 1
      pal <- unlist(c$diverging)
      p <- p + scale_fill_gradient2(low = pal[1], mid = pal[2], high = pal[3], midpoint = op("center"),
                                    limits = op("center") + c(-limit, limit), na.value = c$missing)
    } else {
      pal <- unlist(c$sequential)
      p <- p + scale_fill_gradientn(colours = pal, na.value = c$missing)
    }
    p <- p + coord_fixed() + theme(axis.line = element_blank(), axis.ticks = element_blank(),
                                  axis.text.x = element_text(angle = 45, hjust = 1))
  } else if (type == "volcano") {
    d$.score <- -log10(d$p_value)
    d$.status <- ifelse(d$p_value <= op("p_threshold"), ifelse(d$effect >= op("effect_null"), "Above reference", "Below reference"), "Below threshold")
    p <- ggplot(d, aes(effect, .score, colour = .status)) +
      geom_hline(yintercept = -log10(op("p_threshold")), linetype = "dashed", linewidth = m$reference_width_mm, colour = c$reference) +
      geom_vline(xintercept = op("effect_null"), linewidth = m$reference_width_mm, colour = c$muted) +
      geom_point(size = m$point_mm * .55, alpha = m$point_alpha) +
      scale_colour_manual(values = c("Below reference" = c$negative, "Above reference" = c$positive, "Below threshold" = c$neutral)) +
      labs(x = op("effect_label"), y = paste0("-log10(", op("p_type"), " P)"), colour = NULL)
    if (identical(op("x_scale", "linear"), "log10")) p <- p + scale_x_log10()
    label_values <- unlist(op("label_values", character()))
    if (length(label_values)) p <- p + ggrepel::geom_text_repel(data = d, aes(label = ifelse(label %in% label_values, label, "")),
      family = style$typography$family, size = style$typography$tick_pt / ggplot2::.pt,
      colour = c$text, max.overlaps = Inf, seed = 20261128, min.segment.length = 0,
      box.padding = grid::unit(1, "mm"), point.padding = grid::unit(2, "mm"),
      point.size = m$point_mm * .55, force = 5, force_pull = .2, max.iter = 20000, max.time = Inf)
  } else if (type == "trajectory") {
    p <- ggplot(d, aes(x, estimate, colour = group, fill = group, group = group)) +
      geom_ribbon(aes(ymin = lower, ymax = upper), alpha = m$band_alpha, colour = NA) +
      geom_line(linewidth = m$line_width_mm) +
      labs(x = op("x_label", "x"), y = op("y_label", "Estimate"), colour = NULL, fill = NULL)
    p <- .studio_scales(p, d$group, style, options)
    if (!show_groups) p <- p + guides(colour = "none", fill = "none")
  } else if (type == "roc") {
    d$model <- factor(d$model, levels = unlist(op("group_order", unique(d$model))))
    p <- ggplot(d, aes(fpr, tpr, colour = model)) +
      annotate("segment", x = 0, y = 0, xend = 1, yend = 1, linewidth = m$reference_width_mm, linetype = "dashed", colour = c$reference) +
      geom_path(linewidth = m$line_width_mm) +
      scale_x_continuous(limits = c(0, 1), breaks = seq(0, 1, .25), expand = expansion(mult = .015)) +
      scale_y_continuous(limits = c(0, 1), breaks = seq(0, 1, .25), expand = expansion(mult = .015)) +
      coord_fixed() + labs(x = "False positive rate", y = "True positive rate", colour = NULL)
    p <- .studio_scales(p, d$model, style, options)
  } else if (type == "distribution") {
    p <- ggplot(d, aes(group, value, colour = group, fill = group)) +
      geom_boxplot(width = .45, outlier.shape = NA, alpha = .12, linewidth = m$axis_width_mm)
    if (isTRUE(op("paired", FALSE))) {
      p <- p + geom_line(aes(group = id), colour = c$neutral, linewidth = .25, alpha = .55) +
        geom_point(size = m$point_mm * .65, alpha = m$point_alpha)
    } else p <- p + geom_point(position = position_jitter(width = .12, height = 0, seed = 20261128),
                               size = m$point_mm * .65, alpha = m$point_alpha)
    p <- p + labs(x = NULL, y = op("y_label", "Value"))
    p <- .studio_scales(p, d$group, style, options) + guides(colour = "none", fill = "none")
  } else if (type == "lollipop") {
    d$label <- factor(d$label, levels = rev(unique(d$label)))
    p <- ggplot(d, aes(value, label, colour = group)) +
      geom_segment(aes(x = 0, xend = value, yend = label), linewidth = m$line_width_mm) +
      geom_point(size = m$point_mm) + labs(x = op("x_label", "Value"), y = NULL, colour = NULL)
    p <- .studio_scales(p, d$group, style, options)
    if (!show_groups) p <- p + guides(colour = "none", fill = "none")
  } else if (type == "bar_interval") {
    d$label <- factor(d$label, levels = unique(d$label))
    p <- ggplot(d, aes(label, estimate, fill = group)) +
      geom_col(width = .62, alpha = .85) +
      geom_errorbar(aes(ymin = lower, ymax = upper), width = .16, linewidth = m$interval_width_mm, colour = c$text) +
      labs(x = NULL, y = op("y_label", "Estimate"), fill = NULL)
    p <- .studio_scales(p, d$group, style, options)
    if (!show_groups) p <- p + guides(colour = "none", fill = "none")
  } else stop("Unsupported R template")
  # Deliberately no tests, regression fitting, AUC calculation or sample filtering.
  p <- p + studio_theme(style = style)
  if (type == "heatmap") p <- p + theme(axis.line = element_blank(), axis.ticks = element_blank(), axis.text.x = element_text(angle = 45, hjust = 1)) +
    guides(fill = guide_colourbar(barwidth = grid::unit(25, "mm"), barheight = grid::unit(3, "mm")))
  if (isTRUE(op("demo", FALSE))) p <- p + labs(caption = "Synthetic data | style demonstration")
  if (!is.null(op("title"))) p <- p + labs(title = op("title"))
  if (!is.null(op("caption"))) p <- p + labs(caption = op("caption"))
  p
}

studio_plot <- function(type, data, profile = "main", options = list(), family = NULL) {
  # Public R entry point uses exactly the same strict contract as the CLI.
  input <- tempfile(fileext = ".csv")
  opt <- tempfile(fileext = ".json")
  validated <- tempfile(fileext = ".json")
  on.exit(unlink(c(input, opt, validated)), add = TRUE)
  .studio_write_csv(data, input)
  jsonlite::write_json(options, opt, auto_unbox = TRUE, null = "null", digits = NA)
  args <- c(shQuote(file.path(.studio_root, "06_scripts", "figstudio.py")), "validate", "--type", type,
            "--data", shQuote(input), "--options", shQuote(opt), "--write-validated", shQuote(validated))
  result <- suppressWarnings(system2(.studio_python(), args, stdout = TRUE, stderr = TRUE))
  status <- attr(result, "status")
  if (!is.null(status) && status != 0) stop(paste(result, collapse = "\n"), call. = FALSE)
  checked <- jsonlite::read_json(validated, simplifyVector = TRUE)
  if (type %in% c("network", "image_plate")) stop("Use the Python CLI for this template")
  style <- studio_style(profile, family)
  p <- .studio_build(type, checked$records, checked$options, style)
  attr(p, "figstudio_style") <- style
  attr(p, "figstudio_trace") <- list(type = type, profile = profile, style_family = family,
    source_sha256 = checked$source_sha256, n_rows = checked$n_rows,
    options = checked$options, source_data = checked$records,
    n_independent = checked$options$independent_ids,
    data_kind = if (isTRUE(checked$options$demo)) "synthetic" else "user_supplied_unverified")
  p
}

studio_save <- function(plot, prefix, width_mm = 90, height_mm = 76, profile = "main", dpi = 300,
                     overwrite = FALSE, source_data = NULL, metadata = list(), style = NULL,
                     panel_sources = NULL,
                     alignment_exemptions = list(), run_audit = TRUE) {
  if (is.null(style)) style <- attr(plot, "figstudio_style")
  if (is.null(style)) style <- studio_style(profile)
  profile <- style$profile
  trace <- attr(plot, "figstudio_trace")
  if (!is.null(trace)) {
    if (is.null(source_data)) source_data <- trace$source_data
    trace$source_data <- NULL
    if (is.null(panel_sources)) panel_sources <- trace$panel_sources
    trace$panel_sources <- NULL
    metadata <- .studio_merge(trace, metadata)
  }
  valid_source <- function(x) is.data.frame(x) && nrow(x) > 0 && ncol(x) > 0
  if (!is.null(source_data) && !valid_source(source_data)) stop("source_data must be a nonempty data.frame")
  if (!is.null(panel_sources) && (!is.list(panel_sources) || !length(panel_sources) ||
      !all(vapply(panel_sources, valid_source, logical(1))))) {
    stop("panel_sources must be a nonempty list of nonempty data.frames")
  }
  if (inherits(plot, "patchwork") && (is.null(panel_sources) || length(panel_sources) < 2)) {
    stop("A composition requires the source data for every panel")
  }
  if (!is.null(trace$panels) && length(panel_sources) != length(trace$panels)) {
    stop("The number of panel sources must equal the traced panel count")
  }
  if (is.null(source_data) && is.null(panel_sources)) {
    stop("Provide a studio_plot object with trace, or explicit source_data/panel_sources and metadata")
  }
  if (any(!is.finite(c(width_mm, height_mm))) || min(width_mm, height_mm) <= 0) stop("Physical dimensions must be positive")
  files <- paste0(prefix, c(".pdf", ".svg", ".png", ".manifest.json", ".source.csv"))
  if (!overwrite && any(file.exists(files))) stop("Output exists; choose a new prefix or overwrite=TRUE")
  dir.create(dirname(prefix), recursive = TRUE, showWarnings = FALSE)
  w <- width_mm / 25.4
  h <- height_mm / 25.4
  if (inherits(plot, "patchwork")) {
    source(file.path(.studio_root, "06_scripts", "R", "alignment_adapter.R"), local = TRUE)
    require_patchwork_panel_alignment(plot,
      manifest_path = paste0(prefix, ".alignment-layout.json"), report_path = paste0(prefix, ".alignment.json"),
      overlay_svg = paste0(prefix, ".alignment.svg"), width_in = w, height_in = h,
      exemptions = alignment_exemptions,
      audit_script = file.path(.studio_root, "06_scripts", "qa_tools", "audit_panel_alignment.py"),
      python = .studio_python(), strict = TRUE, font_family = style$typography$family)
  } else {
    jsonlite::write_json(list(status = "NOT APPLICABLE", reason = "Single plot area"),
                          paste0(prefix, ".alignment.json"), auto_unbox = TRUE, pretty = TRUE)
  }
  grDevices::cairo_pdf(paste0(prefix, ".pdf"), width = w, height = h, family = style$typography$family, onefile = TRUE)
  print(plot)
  grDevices::dev.off()
  svglite::svglite(paste0(prefix, ".svg"), width = w, height = h, bg = style$colors$background)
  print(plot)
  grDevices::dev.off()
  ragg::agg_png(paste0(prefix, ".png"), width = width_mm, height = height_mm, units = "mm", res = dpi,
                background = style$colors$background)
  print(plot)
  grDevices::dev.off()
  if (!is.null(source_data)) .studio_write_csv(source_data, paste0(prefix, ".source.csv"))
  if (!is.null(panel_sources)) {
    folder <- paste0(prefix, ".sources")
    dir.create(folder, recursive = TRUE, showWarnings = FALSE)
    for (i in seq_along(panel_sources)) {
      .studio_write_csv(panel_sources[[i]], file.path(folder, sprintf("panel-%02d.csv", i)))
    }
    metadata$panel_source_files <- sprintf("%s.sources/panel-%02d.csv", basename(prefix), seq_along(panel_sources))
  }
  jsonlite::write_json(style, paste0(prefix, ".resolved-style.json"), auto_unbox = TRUE, pretty = TRUE)
  metadata$backend <- "r"
  metadata$profile <- profile
  metadata$dimensions_mm <- c(width_mm, height_mm)
  metadata$R <- R.version.string
  metadata$ggplot2 <- as.character(utils::packageVersion("ggplot2"))
  metadata$style_version <- style$version
  metadata$font <- style$typography$family
  metadata$note <- "Engineering rendering, not numerical replication or journal compliance"
  jsonlite::write_json(metadata, paste0(prefix, ".manifest.json"), auto_unbox = TRUE, pretty = TRUE, null = "null", digits = NA)
  if (isTRUE(run_audit)) {
    result <- suppressWarnings(system2(.studio_python(), c(shQuote(file.path(.studio_root, "06_scripts", "figstudio.py")),
      "audit", shQuote(prefix)), stdout = TRUE, stderr = TRUE))
    status <- attr(result, "status")
    if (!is.null(status) && status != 0) stop(paste(result, collapse = "\n"), call. = FALSE)
  }
  invisible(files)
}

studio_compose <- function(plots, ncol = 2, profile = "main", labels = "a", widths = NULL, heights = NULL,
                        style = NULL, family = NULL, guides = "keep") {
  if (length(plots) < 2) stop("A composition requires at least two plots")
  if (any(!vapply(plots, inherits, logical(1), what = "ggplot"))) stop("Every panel must be an R ggplot object")
  if (is.null(style)) style <- studio_style(profile, family)
  if (identical(style$layout$panel_labels, "uppercase") && identical(labels, "a")) labels <- "A"
  gap <- style$layout$gap_mm / 2
  p <- patchwork::wrap_plots(plots, ncol = ncol, widths = widths, heights = heights, guides = guides) +
    patchwork::plot_annotation(tag_levels = labels) & studio_theme(style = style) &
    theme(plot.margin = margin(gap, gap, gap, gap, "mm"))
  attr(p, "figstudio_style") <- style
  traces <- lapply(plots, function(x) attr(x, "figstudio_trace"))
  if (all(vapply(traces, Negate(is.null), logical(1)))) {
    attr(p, "figstudio_trace") <- list(type = "composition", profile = profile,
      panels = lapply(traces, function(x) { x$source_data <- NULL; x }),
      panel_sources = lapply(traces, function(x) x$source_data),
      data_kind = if (all(vapply(traces, function(x) identical(x$data_kind, "synthetic"), logical(1)))) "synthetic" else "user_supplied_unverified")
  }
  p
}
