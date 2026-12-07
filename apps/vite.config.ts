import { defineConfig } from "vite-plus";

const sharedIgnorePatterns = [
  "**/dist/**",
  "**/.astro/**",
  "**/.agents/**",
  "**/.claude/**",
  "**/.claude-flow/**",
  "**/.impeccable/**",
  "**/.swarm/**",
  "**/skills-lock.json",
];

export default defineConfig({
  defaultPackage: "./web",
  run: {
    cache: {
      scripts: false,
      tasks: true,
    },
    tasks: {
      validate: {
        command: "vp check && vp run -r --cache typecheck && vp run -r --cache build",
        cache: false,
      },
    },
  },
  fmt: {
    ignorePatterns: [...sharedIgnorePatterns, "pnpm-lock.yaml"],
  },
  lint: {
    ignorePatterns: sharedIgnorePatterns,
    jsPlugins: [{ name: "vite-plus", specifier: "vite-plus/oxlint-plugin" }],
    rules: {
      "vite-plus/prefer-vite-plus-imports": "error",
    },
    options: {
      typeAware: true,
      typeCheck: true,
    },
  },
});
