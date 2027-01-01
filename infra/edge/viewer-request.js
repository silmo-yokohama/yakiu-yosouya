// 仕様: SCR-common
// 設計: ARC-pages, ARC-guards
// CloudFront の入口で動く。合言葉を確かめ、/ で終わる住所に index.html を補う。
// CloudFront だけの書き方で、ほかから読み込めない。試すときは viewer-request.test.ts のように文字として読む
import crypto from "crypto";

// Terraform が、合言葉を SHA-256 にした値と入れ替える。空なら、誰でも見られる
const PASSWORD_SHA256 = "__PASSWORD_SHA256__";

// 名前は何を入れてもよい。見るのは合言葉だけ
function knowsPassword(header) {
  const sent = header ? header.value : "";
  if (!sent.startsWith("Basic ")) return false;
  const pair = Buffer.from(sent.slice(6), "base64").toString();
  const password = pair.slice(pair.indexOf(":") + 1);
  const hash = crypto.createHash("sha256").update(password).digest("hex");
  return hash === PASSWORD_SHA256;
}

// eslint-disable-next-line @typescript-eslint/no-unused-vars -- CloudFront が名前で呼ぶため
function handler(event) {
  const request = event.request;
  if (PASSWORD_SHA256 && !knowsPassword(request.headers.authorization)) {
    return {
      statusCode: 401,
      statusDescription: "Unauthorized",
      headers: {
        "www-authenticate": { value: 'Basic realm="yakiu", charset="UTF-8"' },
        "cache-control": { value: "no-store" },
      },
    };
  }
  const last = request.uri.slice(request.uri.lastIndexOf("/") + 1);
  if (last === "") {
    request.uri += "index.html";
  } else if (!last.includes(".")) {
    // ページの住所は、どれも / で終わる。// で始まる住所は、よそのサイトへの転送になるので飛ばさない
    if (request.uri.startsWith("//")) return { statusCode: 404 };
    return {
      statusCode: 301,
      statusDescription: "Moved Permanently",
      headers: { location: { value: `${request.uri}/` } },
    };
  }
  return request;
}
