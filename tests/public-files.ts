// 仕様: OVW-promises
// 公開リポジトリに入れないと決めたものが、ファイルに混ざっていないかを見分ける

/** 絵、集めた記録、控えのファイル。絵は S3 に、記録はデータベースに置く */
const BANNED_FILE =
  /\.(png|jpe?g|gif|webp|avif|bmp|ico|pdf|csv|tsv|xlsx?|jsonl|ndjson|parquet|sqlite3?|db|dump|zip|gz)$/i;

/** 取り込んだページの写しと、テストの見本を見分ける印。見本のページには、これを入れる */
export const SAMPLE_MARK = "架空の見本";

/** アカウント番号。AWS の住所（ARN）、コンテナの置き場、「account」と書いた行に入ったもの */
const ACCOUNT =
  /\barn:aws[a-z-]*:[a-z0-9-]*:[a-z0-9-]*:\d{12}:|\b\d{12}\.dkr\.ecr\.|account[^\n]{0,40}?\b\d{12}\b/i;

/** 記録の形のファイルを置くフォルダ。ここの JSON は、見本だけを入れる */
const DATA_JSON = /^batch\/.*\.json$/i;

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
  if (DATA_JSON.test(file) && !text.includes(SAMPLE_MARK))
    problems.push(`集めた記録は入れない。見本なら「${SAMPLE_MARK}」と書く`);
  if (!LOCK.test(file) && ACCOUNT.test(text))
    problems.push("AWS のアカウント番号は入れない");
  if (
    !LOCK.test(file) &&
    (text.match(MAIL) ?? []).some((mail) => !NOT_ADDRESS.test(mail))
  )
    problems.push("メールアドレスは入れない");
  return problems;
}
