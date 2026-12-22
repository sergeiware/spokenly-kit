# What would be better built into Spokenly

Each item is something this package works around today.

1. A CLI or documented file format to list, export and import modes. Today we quit
   the app and rewrite its preferences.
2. Per-mode replacements and vocabulary. Today replacements are global, and we
   apply per-mode ones in a Before-AI script.
3. Reload of external changes without a restart.
4. Replacements that keep leading and trailing line breaks. Today we insert them
   from the Before-AI script.
5. The focused window or pane title passed to mode scripts and to mode activation,
   so terminal clients can get their own mode.
6. Trigger rules generated from a folder of commands, such as agent skills.
