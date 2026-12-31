// 仕様: 全体
import { defineConfig } from "astro/config";

// ページは更新のたびに全部先に作る。サーバーは置かない（docs/design/architecture.md の ARC-pages）
export default defineConfig({
  output: "static",
});
