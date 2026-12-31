<script setup lang="ts">
// 仕様: SCR-top
// 設計: ARC-pages
// 貯金の折れ線。なぞった日の貯金を出し、球団名を押すとその線だけを残す。
// 図も数字も先に HTML に入れておき、JavaScript が動かないときは最後の日の数字が読める
import { computed, onMounted, ref } from "vue";

import { addDays, monthDay } from "../../domain/dates";
import { savingsText } from "../../domain/format";
import {
  CHART,
  dayOfX,
  readingAt,
  savingsChart,
  xOfDay,
} from "../../domain/savings";
import type { IsoDate, LeagueStandings } from "../../domain/site";
import { TEAMS } from "../../domain/teams";
import type { TeamCode } from "../../domain/teams";

const props = defineProps<{
  name: string;
  series: LeagueStandings["savings"];
  openingDay: IsoDate;
  through: IsoDate;
}>();

const chart = savingsChart(props.series, props.openingDay, props.through);
const ready = ref(false);
const day = ref<number | null>(null);
const picked = ref<TeamCode | null>(null);
onMounted(() => {
  ready.value = true;
});

const date = computed(() => addDays(chart.from, day.value ?? chart.days));
const reading = computed(() => readingAt(props.series, date.value));
const summary = readingAt(props.series, props.through)
  .map(({ team, value }) => `${TEAMS[team].name}${savingsText(value)}`)
  .join("、");
// 選んだ線が、ほかの線の下に隠れないようにする
const lines = computed(() =>
  chart.lines.toSorted(
    (a, b) => Number(a.team === picked.value) - Number(b.team === picked.value),
  ),
);

function trace(event: PointerEvent) {
  const box = (event.currentTarget as SVGElement).getBoundingClientRect();
  const x = ((event.clientX - box.left) / box.width) * CHART.width;
  if (x <= CHART.right + 6) day.value = dayOfX(x, chart.days);
}
function pick(team: TeamCode) {
  picked.value = picked.value === team ? null : team;
}
</script>

<template>
  <figure>
    <figcaption>貯金の動き</figcaption>
    <p class="reading">
      <b>{{ monthDay(date) }}</b>
      <span v-for="{ team, value } in reading" :key="team"
        >{{ TEAMS[team].name }}<b>{{ savingsText(value) }}</b></span
      >
    </p>
    <svg
      :viewBox="`0 0 ${CHART.width} ${CHART.height}`"
      role="group"
      :aria-label="`${name}の貯金の折れ線。${summary}`"
      @pointerdown="trace"
      @pointermove="trace"
      @pointerleave="day = null"
    >
      <g v-for="tick in chart.ticks" :key="tick.text" aria-hidden="true">
        <line
          :x1="CHART.left"
          :x2="CHART.right"
          :y1="tick.y"
          :y2="tick.y"
          :class="['tick', { zero: tick.zero }]"
        />
        <text :x="CHART.left - 5" :y="tick.y + 4" text-anchor="end">
          {{ tick.text }}
        </text>
      </g>
      <text
        v-for="month in chart.months"
        :key="month.text"
        :x="month.x"
        :y="CHART.height - 6"
        text-anchor="middle"
        aria-hidden="true"
      >
        {{ month.text }}
      </text>
      <g
        v-for="line in lines"
        :key="line.team"
        :class="['team', { faded: picked && picked !== line.team }]"
      >
        <path :d="line.path" class="edge" />
        <path :d="line.path" :stroke="TEAMS[line.team].color" />
        <path
          :d="`M${CHART.right} ${line.endY}L${CHART.right + 12} ${line.labelY}`"
          class="lead"
        />
        <g
          :role="ready ? 'button' : undefined"
          :tabindex="ready ? 0 : undefined"
          :aria-pressed="ready ? picked === line.team : undefined"
          :aria-label="`${TEAMS[line.team].name}の線だけを残す`"
          class="label"
          @click="pick(line.team)"
          @keydown.enter.prevent="pick(line.team)"
          @keydown.space.prevent="pick(line.team)"
        >
          <rect
            :x="CHART.right + 12"
            :y="line.labelY - 9"
            :width="line.labelWidth"
            height="18"
            rx="3"
            :fill="TEAMS[line.team].color"
          />
          <text
            :x="CHART.right + 12 + line.labelWidth / 2"
            :y="line.labelY + 4"
            text-anchor="middle"
            :style="{ fill: TEAMS[line.team].ink }"
          >
            {{ TEAMS[line.team].name }}
          </text>
        </g>
      </g>
      <line
        v-if="day !== null"
        :x1="xOfDay(day, chart.days)"
        :x2="xOfDay(day, chart.days)"
        :y1="CHART.top - 4"
        :y2="CHART.bottom"
        class="cursor"
      />
    </svg>
  </figure>
</template>

<style scoped>
figure {
  margin: 14px 0 0;
  padding: 10px 8px 6px;
  border: 2.5px solid var(--ink);
  border-radius: 12px;
  background: #fff;
}
figcaption {
  margin: 0 6px 2px;
  font: 900 16px/1.4 var(--display);
}
.reading {
  display: flex;
  flex-wrap: wrap;
  gap: 0 10px;
  margin: 0 6px 4px;
  font-size: 12.5px;
  line-height: 1.6;
}
.reading > b {
  flex: 0 0 100%;
}
.reading span b {
  margin-left: 3px;
}
svg {
  width: 100%;
  max-width: 520px;
  height: auto;
  margin: 0 auto;
  touch-action: pan-y;
}
text {
  fill: var(--ink);
  font: 500 11px var(--body);
}
.tick {
  stroke: var(--ink);
  opacity: 0.14;
}
.zero {
  stroke-width: 2;
  opacity: 0.8;
}
.team {
  transition: opacity 0.15s;
}
.team path {
  fill: none;
  stroke-width: 2.6;
  stroke-linejoin: round;
}
.team .edge {
  stroke: var(--ink);
  stroke-width: 4.6;
}
.team .lead {
  stroke: var(--ink);
  stroke-width: 1.2;
}
.faded {
  opacity: 0.16;
}
.label {
  cursor: pointer;
}
.label rect {
  stroke: var(--ink);
  stroke-width: 1.4;
}
.label text {
  font: 900 10.5px var(--display);
}
.cursor {
  stroke: var(--ink);
  stroke-dasharray: 3 3;
  stroke-width: 1.5;
}
</style>
