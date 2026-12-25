// Copyright 2026 BitWise Media Group Ltd
// SPDX-License-Identifier: MIT
//
// Repo-local prose lint config: extends the toolchain house rules
// (.mise/.eslint-prose.config.mjs) rather than copying them, so house rule
// changes still flow in; prose.sh prefers this file over the house one.
// Only the deltas below are repo-specific.
import house from "./.mise/.eslint-prose.config.mjs";

export default [
  ...house,
  // Command and skill files open with YAML front matter; without it the
  // argument-hint values ("[name]") parse as markdown link labels.
  {
    files: ["**/*.md"],
    languageOptions: { frontmatter: "yaml" },
  },
];
