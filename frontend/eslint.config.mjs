import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const compat = new FlatCompat({
  baseDirectory: __dirname,
});

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: [
                "*non-authoritative*",
                "*crop-defect*",
                "*-trace.svg",
                "*upscaled*",
                "*brand/icons*",
                "*brand/favicons*",
              ],
              message:
                "Quarantined brand assets (PH-IMPL-001) must never be imported into production or staging code.",
            },
          ],
        },
      ],
    },
  },
];

export default eslintConfig;
