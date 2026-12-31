<script setup lang="ts">
// 仕様: SCR-archive
// 設計: ARC-pages, ARC-guards
// 過去の答え合わせの一覧。日付と球団で絞り込み、行を押すと試合前の理由を開く。
// JavaScript が動かないときは、全部の試合が並び、行は試合のページへのリンクになる
import { computed, onMounted, ref } from "vue";

import { ADDRESS } from "../../domain/address";
import { monthDayWeek } from "../../domain/dates";
import { filterRows, groupByDate, tally } from "../../domain/results";
import type { ResultRow } from "../../domain/results";
import type { IsoDate } from "../../domain/site";
import { TEAMS, TEAM_CODES } from "../../domain/teams";
import type { TeamCode } from "../../domain/teams";

const props = defineProps<{ rows: readonly ResultRow[] }>();

const ready = ref(false);
const date = ref<IsoDate | null>(null);
const team = ref<TeamCode | null>(null);
const opened = ref<string | null>(null);
/** 試合のページから読んだ理由。読めなかった試合は空の並び */
const reasons = ref<Record<string, readonly string[]>>({});
onMounted(() => {
  ready.value = true;
});

const dates = [...new Set(props.rows.map((row) => row.date))];
const shown = computed(() =>
  filterRows(props.rows, { date: date.value, team: team.value }),
);
const groups = computed(() => groupByDate(shown.value));
const result = computed(() => tally(shown.value));

/** 試合のページの「そう読んだ理由」から、文字だけを取り出す。HTML のままは使わない */
async function readReasons(id: string): Promise<string[]> {
  const response = await fetch(ADDRESS.game(id));
  if (!response.ok) return [];
  const page = new DOMParser().parseFromString(
    await response.text(),
    "text/html",
  );
  return [...page.querySelectorAll("[data-reasons] li")].map((item) =>
    [...item.querySelectorAll("b, p")]
      .map((part) => part.textContent.trim())
      .join("。"),
  );
}

async function toggle(id: string) {
  opened.value = opened.value === id ? null : id;
  if (reasons.value[id]?.length) return;
  const found = await readReasons(id).catch(() => []);
  reasons.value = { ...reasons.value, [id]: found };
}
</script>

<template>
  <div class="filters">
    <noscript>
      <p>絞り込みには JavaScript が要ります。下に全部の試合が並んでいます</p>
    </noscript>
    <label>
      日付
      <select v-model="date" :disabled="!ready">
        <option :value="null">全部の日</option>
        <option v-for="each in dates" :key="each" :value="each">
          {{ monthDayWeek(each) }}
        </option>
      </select>
    </label>
    <div role="group" aria-label="球団" class="teams">
      <button
        type="button"
        :disabled="!ready"
        :aria-pressed="team === null"
        @click="team = null"
      >
        全球団
      </button>
      <button
        v-for="code in TEAM_CODES"
        :key="code"
        type="button"
        :disabled="!ready"
        :aria-pressed="team === code"
        @click="team = code"
      >
        {{ TEAMS[code].name }}
      </button>
    </div>
  </div>

  <div aria-live="polite">
    <p class="tally">
      <span v-for="(count, mark) in result.counts" :key="mark"
        ><b>{{ count }}</b
        >{{ mark }}</span
      >
    </p>
    <p v-if="result.rate !== null" class="rate">
      勝敗が当たったのは{{ result.rate }}%
    </p>
    <p v-if="shown.length === 0" class="empty">
      この条件に合う試合はありません
    </p>
  </div>

  <section v-for="group in groups" :key="group.date">
    <h2>{{ monthDayWeek(group.date) }}</h2>
    <ul>
      <li v-for="row in group.rows" :key="row.id">
        <component
          :is="ready ? 'button' : 'a'"
          :type="ready ? 'button' : undefined"
          :href="ready ? undefined : ADDRESS.game(row.id)"
          :aria-expanded="ready ? opened === row.id : undefined"
          class="row"
          @click="toggle(row.id)"
        >
          <b
            v-if="row.mark"
            :class="['mark', row.mark === '×' ? 'miss' : 'hit']"
            >{{ row.mark }}</b
          >
          <b v-else class="mark word">{{ row.label }}</b>
          <span class="game">
            <span
              class="team"
              :style="{
                background: TEAMS[row.home].color,
                color: TEAMS[row.home].ink,
              }"
              >{{ TEAMS[row.home].name }}</span
            >
            <i>{{
              row.result ? `${row.result.home}-${row.result.visitor}` : "対"
            }}</i>
            <span
              class="team"
              :style="{
                background: TEAMS[row.visitor].color,
                color: TEAMS[row.visitor].ink,
              }"
              >{{ TEAMS[row.visitor].name }}</span
            >
          </span>
          <small
            ><template v-if="row.number">{{ row.number }}<br /></template
            >{{
              row.predicted
                ? `予想 ${row.predicted.home}-${row.predicted.visitor}`
                : "予想なし"
            }}</small
          >
        </component>
        <div v-if="opened === row.id" class="reasons">
          <p v-if="!reasons[row.id]">読み込み中</p>
          <p v-else-if="reasons[row.id]?.length === 0">
            ここに出せる理由がありません
          </p>
          <ul v-else>
            <li v-for="reason in reasons[row.id]" :key="reason">
              {{ reason }}
            </li>
          </ul>
          <a :href="ADDRESS.game(row.id)">試合のページを開く</a>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.filters {
  margin-bottom: 16px;
  padding: 12px 10px;
  border: 2.5px solid var(--ink);
  border-radius: 10px;
  background: var(--paper);
  font-size: 14px;
  font-weight: 700;
}
label {
  display: flex;
  align-items: center;
  gap: 10px;
  white-space: nowrap;
}
select,
.teams button {
  min-height: 44px;
  border: 2px solid var(--ink);
  border-radius: 6px;
  background: #fff;
  color: var(--ink);
}
select {
  flex: 1;
  padding: 0 8px;
  font-size: 16px;
}
.teams {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
  margin-top: 10px;
}
.teams button {
  padding: 0;
  line-height: 1.2;
  white-space: nowrap;
}
.teams button:first-child {
  grid-column: 1 / -1;
}
.teams [aria-pressed="true"] {
  background: var(--sun);
}
.tally {
  display: flex;
  gap: 8px;
}
.tally span {
  flex: 1;
  padding: 6px 4px;
  border: 2.5px solid var(--ink);
  border-radius: 8px;
  background: #fff;
  font: 900 18px/1.3 var(--display);
  text-align: center;
}
.tally b {
  margin-right: 6px;
  font: 700 34px/1 var(--number);
}
.rate {
  font-size: 13.5px;
}
.empty {
  padding: 24px 0;
  font-weight: 700;
  text-align: center;
}
/* 1シーズンぶん並ぶので、見えていない日は描かない */
section {
  content-visibility: auto;
  contain-intrinsic-size: auto 400px;
}
h2 {
  margin: 22px 0 4px;
  font-size: 19px;
}
ul {
  list-style: none;
}
section > ul > li {
  border-bottom: var(--dotted);
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 58px;
  padding: 0;
  border: 0;
  background: none;
  text-align: left;
  text-decoration: none;
}
.row[aria-expanded="true"] {
  background: #fff1b8;
}
.mark {
  flex: 0 0 36px;
  font: 900 24px/1 var(--display);
}
.word {
  text-wrap: balance;
  font-size: 12px;
  line-height: 1.25;
}
.game {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 6px;
}
.game i {
  font: 700 27px/1 var(--number);
  white-space: nowrap;
}
.team {
  padding: 3px 6px;
  border-radius: 4px;
  box-shadow: inset 0 0 0 1.5px var(--ink);
  font: 900 13px/1.4 var(--display);
  white-space: nowrap;
}
small {
  flex: none;
  font-size: 13px;
  font-weight: 700;
}
.reasons {
  margin-bottom: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #fff;
  font-size: 15.5px;
  line-height: 1.75;
}
.reasons li + li {
  margin-top: 6px;
}
.reasons a {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  font-weight: 700;
}
@media (max-width: 374px) {
  .teams button {
    font-size: 12.5px;
  }
  .game {
    gap: 4px;
  }
  .game i {
    font-size: 21px;
  }
  .team {
    padding: 2px 4px;
    font-size: 11px;
  }
  small {
    font-size: 11.5px;
  }
  .row {
    gap: 5px;
  }
  .mark {
    flex-basis: 33px;
  }
  .word {
    font-size: 11px;
  }
}
</style>
