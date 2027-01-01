// 仕様: 全体
import vue from "@astrojs/vue";
import { defineConfig } from "astro/config";

// ページは更新のたびに全部先に作る。サーバーは置かない（docs/design/architecture.md の ARC-pages）
export default defineConfig({
  output: "static",
  // 動きのある部品だけに使う（docs/decisions/app/0010）
  integrations: [vue()],
  // 読み込んでよい先を、このサイトと字の形（Google Fonts）だけにする。ページに入れた文が、
  // プログラムとして動かないようにするため（docs/design/architecture.md の ARC-guards）
  security: {
    csp: {
      directives: [
        "default-src 'self'",
        "img-src 'self' data:",
        "font-src 'self' https://fonts.gstatic.com",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
      ],
      styleDirective: {
        resources: [
          "'self'",
          "https://fonts.googleapis.com",
          // グラフの位置は、部品の style で決めている
          { resource: "'unsafe-inline'", kind: "attribute" },
        ],
      },
    },
  },
});
