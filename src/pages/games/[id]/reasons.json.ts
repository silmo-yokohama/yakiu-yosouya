// 仕様: SCR-archive
// 設計: ARC-pages
// 試合前の理由だけの小さなファイル。過去の答え合わせで、行を開いたときに読む
import { loadSite } from "../../../data/site";
import { reasonLines } from "../../../domain/results";

export function getStaticPaths() {
  return loadSite().games.map((game) => ({
    params: { id: game.id },
    props: { lines: reasonLines(game) },
  }));
}

export function GET({ props }: { props: { lines: string[] } }): Response {
  return Response.json(props.lines);
}
