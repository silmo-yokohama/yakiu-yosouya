// 仕様: 全体
import vue from "@astrojs/vue";
import { defineConfig } from "astro/config";

// ページは更新のたびに全部先に作る。サーバーは置かない（docs/design/architecture.md の ARC-pages）
export default defineConfig({
  output: "static",
  // 動きのある部品だけに使う（docs/decisions/app/0010）
  integrations: [vue()],
});
