// 仕様: SCR-common
// 設計: ARC-services, ARC-pages
// ページを組み立てて S3 に置く Lambda の入口。S3 の道具は Lambda に入っているものを使う
import {
  cpSync,
  existsSync,
  mkdirSync,
  readdirSync,
  rmSync,
  symlinkSync,
} from "node:fs";
import { join } from "node:path";
import {
  DeleteObjectsCommand,
  GetObjectCommand,
  ListObjectsV2Command,
  PutObjectCommand,
  S3Client,
} from "@aws-sdk/client-s3";
import { takeData, takeRoutine } from "./data.mjs";
import { publish } from "./publish.mjs";

const CODE = process.env.LAMBDA_TASK_ROOT ?? process.cwd();
// 書けるのは /tmp だけで、Astro は組み立ての途中のファイルを置き場の中に書く
const WORK = "/tmp/site";
const OUT = join(WORK, "dist");

async function readData(Key) {
  const Bucket = process.env.DATA_BUCKET;
  if (!Bucket) return null;
  const { Body } = await new S3Client({}).send(
    new GetObjectCommand({ Bucket, Key }),
  );
  return Body.transformToString();
}

async function buildPages() {
  rmSync(WORK, { recursive: true, force: true });
  mkdirSync(WORK, { recursive: true });
  // 何で組み立てるかは pack.sh が決める。ここでは、入っているものを全部写す
  for (const name of readdirSync(CODE))
    if (name === "node_modules")
      symlinkSync(join(CODE, name), join(WORK, name));
    else cpSync(join(CODE, name), join(WORK, name), { recursive: true });
  process.env.ASTRO_TELEMETRY_DISABLED = "1";
  process.env.HOME = "/tmp";
  process.env.SITE_DATA = await takeData(readData, "/tmp/data");
  process.chdir(WORK);
  const { build } = await import("astro");
  // 途中のファイルの置き場は、ふつうは部品のフォルダの中で、Lambda では書けない
  const cacheDir = join(WORK, ".cache");
  await build({ root: WORK, cacheDir, vite: { cacheDir }, logLevel: "warn" });
  if (!existsSync(join(OUT, "index.html")))
    throw new Error("トップのページができていない");
  await takeRoutine(readData, OUT);
}

function siteBucket() {
  const s3 = new S3Client({});
  const Bucket = process.env.SITE_BUCKET;
  return {
    async list(ContinuationToken) {
      const page = await s3.send(
        new ListObjectsV2Command({ Bucket, ContinuationToken }),
      );
      return {
        files: (page.Contents ?? []).map((x) => ({ key: x.Key, etag: x.ETag })),
        next: page.NextContinuationToken,
      };
    },
    async read(Key) {
      const { Body } = await s3.send(new GetObjectCommand({ Bucket, Key }));
      return Body.transformToString();
    },
    put: (Key, Body, headers) =>
      s3.send(new PutObjectCommand({ Bucket, Key, Body, ...headers })),
    async remove(keys) {
      const Objects = keys.map((Key) => ({ Key }));
      const answer = await s3.send(
        new DeleteObjectsCommand({ Bucket, Delete: { Objects, Quiet: true } }),
      );
      return answer.Errors?.length ?? 0;
    },
  };
}

export async function handler() {
  await buildPages();
  return publish(siteBucket(), OUT, new Date());
}
