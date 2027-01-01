// 仕様: SCR-common
// 設計: ARC-pages
import { describe, expect, it } from "vitest";
import { headersOf, planUpload } from "./upload.mjs";

const now = new Date("2027-04-02T00:00:00.000Z");
const stored = (key: string) => ({ key, etag: '"old"' });

describe("planUpload", () => {
  it("中身の変わったものと、新しいものだけを置く", () => {
    const built = [
      { key: "index.html", hash: "new" },
      { key: "about/index.html", hash: "old" },
      { key: "terms/index.html", hash: "new" },
    ];
    const plan = planUpload(
      built,
      [stored("index.html"), stored("about/index.html")],
      {},
      now,
    );
    expect(plan.pages).toEqual(["index.html", "terms/index.html"]);
    expect(plan.remove).toEqual([]);
  });

  it("ページと、ページが読む部品を分ける", () => {
    const built = ["a.html", "_astro/b.css", "c.json"].map((key) => ({
      key,
      hash: "new",
    }));
    const plan = planUpload(built, [], {}, now);
    expect(plan.parts).toEqual(["_astro/b.css", "c.json"]);
    expect(plan.pages).toEqual(["a.html"]);
  });

  it("組み立てになくなったページは消し、手で置いた絵と覚え書きは残す", () => {
    const old = ["games/x/index.html", "pictures/x.svg", "retired.json"];
    expect(planUpload([], old.map(stored), {}, now).remove).toEqual([
      "games/x/index.html",
    ]);
  });

  it("今回初めて使わなくなった部品は、消さずに時刻を覚える", () => {
    const plan = planUpload([], [stored("_astro/a.js")], {}, now);
    expect(plan.remove).toEqual([]);
    expect(plan.retired).toEqual({ "_astro/a.js": "2027-04-02T00:00:00.000Z" });
  });

  it("使わなくなって1日たった部品を消し、1日たたないものは残す", () => {
    const before = {
      "_astro/a.js": "2027-04-01T00:00:00.000Z",
      "_astro/b.js": "2027-04-01T00:00:00.001Z",
    };
    const plan = planUpload([], Object.keys(before).map(stored), before, now);
    expect(plan.remove).toEqual(["_astro/a.js"]);
    expect(plan.retired).toEqual({ "_astro/b.js": "2027-04-01T00:00:00.001Z" });
  });

  it("また使うようになった部品は、覚え書きから外す", () => {
    const plan = planUpload(
      [{ key: "_astro/a.js", hash: "old" }],
      [stored("_astro/a.js")],
      { "_astro/a.js": "2027-03-01T00:00:00.000Z" },
      now,
    );
    expect(plan.retired).toEqual({});
  });
});

describe("headersOf", () => {
  it("ページは1分、名前に中身の印が付く部品は1年、手元に残してよい", () => {
    expect(headersOf("index.html")).toEqual({
      ContentType: "text/html; charset=utf-8",
      CacheControl: "public, max-age=60",
    });
    expect(headersOf("_astro/a.js").CacheControl).toBe(
      "public, max-age=31536000, immutable",
    );
  });

  it("知らない種類のファイルは止める", () => {
    expect(() => headersOf("a.exe")).toThrow();
  });
});
