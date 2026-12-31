// 仕様: OVW-promises
// 公開リポジトリに入れないと決めたものが、ファイルに混ざっていないかを見分ける

/** 絵、集めた記録、控えのファイル。絵は S3 に、記録はデータベースに置く */
const BANNED_FILE =
  /\.(png|jpe?g|gif|webp|avif|bmp|ico|tiff?|heic|psd|clip|ai|pdf|csv|tsv|xlsx?|jsonl|ndjson|parquet|sqlite3?|db|dump|zip|gz|tgz|tar|7z|rar)$/i;

/** 取り込んだページの写しと、テストの見本を見分ける印。見本のページには、これを入れる */
export const SAMPLE_MARK = "架空の見本";

/** アカウント番号の並び。4桁ずつハイフンで区切った書き方も拾う */
const DIGITS = String.raw`(?<!\d)\d{4}-?\d{4}-?\d{4}(?!\d)`;
/**
 * アカウント番号が入る所。AWS の住所（ARN）、コンテナの置き場、ログインの住所、
 * 権限の JSON、「account」か「アカウント」と書いた行
 */
const ACCOUNT = new RegExp(
  [
    String.raw`\barn:aws[a-z-]*:[a-z0-9-]*:[a-z0-9-]*:${DIGITS}:`,
    String.raw`${DIGITS}\.(dkr\.ecr|signin\.aws)\.`,
    String.raw`"AWS"\s*:\s*\[?\s*"${DIGITS}"`,
    String.raw`(account|アカウント)[^\n]{0,40}?${DIGITS}`,
  ].join("|"),
  "i",
);

/** 記録が入りうる形のファイル。リポジトリのどこにあっても、設定の一覧になければ見本だけを入れる */
const DATA_FILE = /\.(json|ya?ml)$/i;
/**
 * 設定のファイルの一覧。見本の印は要らない。設定を足すときは、`config` という名前のフォルダに置く。
 * 道具が置き場所を決めているものだけを、ここに1つずつ足す
 */
const CONFIG_FILES = [
  /(^|\/)config\//,
  /^\.(github|claude)\//,
  /^(package|package-lock|tsconfig|\.prettierrc)\.json$/,
  /^public\/manifest\.json$/,
];

/** 文の中に埋め込んだ、写真やキャラの絵 */
const EMBEDDED_IMAGE = /data:image\/(?!svg)[a-z.+-]+;base64,/i;

const MAIL = /[\w.+-]+@([\w-]+\.)+[a-z]{2,}/gi;
/** 宛先ではないもの。見本の住所、GitHub の決まった住所、lock に書かれる Git の住所 */
const NOT_ADDRESS =
  /@(example\.(com|org|net)|users\.noreply\.github\.com|github\.com)$/i;

/** 部品の名簿。道具が書くもので、部品の作者の住所が入る。知らせの宛先が入ることはない */
const LOCK = /(^|\/)(package-lock\.json|uv\.lock)$/;

/**
 * 入れないものに当たる理由。当たらなければ空。
 * 見つけた中身は返さない。CI の記録に出て、誰でも読めるため
 */
export function publicProblems(file: string, text: string): string[] {
  if (BANNED_FILE.test(file))
    return ["絵、集めた記録、控えのファイルは入れない"];
  const problems: string[] = [];
  if (/\.html?$/i.test(file) && !text.includes(SAMPLE_MARK))
    problems.push(`ページの写しは入れない。見本なら「${SAMPLE_MARK}」と書く`);
  if (
    DATA_FILE.test(file) &&
    !CONFIG_FILES.some((config) => config.test(file)) &&
    !text.includes(SAMPLE_MARK)
  )
    problems.push(`集めた記録は入れない。見本なら「${SAMPLE_MARK}」と書く`);
  if (EMBEDDED_IMAGE.test(text)) problems.push("絵を埋め込まない");
  if (!LOCK.test(file) && ACCOUNT.test(text))
    problems.push("AWS のアカウント番号は入れない");
  if (
    !LOCK.test(file) &&
    (text.match(MAIL) ?? []).some((mail) => !NOT_ADDRESS.test(mail))
  )
    problems.push("メールアドレスは入れない");
  return problems;
}
