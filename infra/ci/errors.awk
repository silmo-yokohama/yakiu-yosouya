# 設計: ARC-guards
# Terraform の記録から、失敗ごとに、題、どの設定か、AWS の返事だけを取り出す。番号と住所を消した記録（clean.sed）を渡す
# 設定の中身の写しと、Warning の段は出さない

BEGIN {
  # 1つの返事の長さの上限。操作の名前まで読めて、記録を埋めない長さ（infra/ci/ci.test.ts が読む）
  limit = 400
  answer = "(https response error|api error) "
}

function report(   text) {
  if (title == "") return
  # 返事は、題に入ることも、あとの文に入ることもある。途中で折り返されるので、1行につないである
  text = title " " detail
  sub(answer ".*", "", title)
  print substr(title, 1, limit)
  if (place != "") print place
  if (match(text, answer)) {
    text = substr(text, RSTART, limit)
    sub(/ +$/, "", text)
    print text
  } else {
    print "AWS の返事を取り出せなかった"
  }
  title = place = detail = ""
}

/^(Error|Warning): / { report() }
/^Error: / { title = $0; next }
/^Warning: / { next }
title == "" { next }
/^  with / { place = $0; next }
/^  on / || /^ +[0-9]+: / || /^ *$/ { next }
{ detail = detail (detail == "" ? "" : " ") $0 }

END { report() }
