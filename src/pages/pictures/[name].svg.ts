// 仕様: SCR-fans
// 設計: ARC-pages
// 自分で描いた絵を、ファイルとして書き出す
import type { APIRoute } from "astro";

import { OWN_PICTURES } from "../../domain/own-pictures";

export const getStaticPaths = () =>
  [...OWN_PICTURES].map(([name, svg]) => ({
    params: { name },
    props: { svg },
  }));

export const GET: APIRoute<{ svg: string }> = ({ props }) =>
  new Response(props.svg, { headers: { "Content-Type": "image/svg+xml" } });
