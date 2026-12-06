<script setup lang="ts">
import { onMounted, ref, computed, watch, nextTick, onUnmounted } from "vue";
import Evidence from "./Evidence.vue";
import { ChartNoAxesCombined, Download } from "lucide-vue-next";
import * as ec from "echarts/core";
import { LineChart, BarChart, ScatterChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
ec.use([
  LineChart,
  BarChart,
  ScatterChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  CanvasRenderer,
]);
const d = ref<any>(),
  task = ref(0),
  k = ref(3),
  plot = ref<HTMLDivElement>(),
  view = ref(0),
  err = ref(false);
const tasks = ["新读者", "已有读者", "稀疏读者", "权重与消融", "数据与性能", "命中复核", "模型选型"];
const names: any = {
  Pop: "热门榜",
  Content: "内容相似",
  ItemCF: "协同过滤",
  Fixed: "固定混合",
  Count: "按数量调权",
  N: "仅偏好数",
  NH: "偏好数 + 支持度",
  Adaptive: "原自适应",
  ByCount:"精准推荐", BySupport:"分档与支持度联合调参", Global:"全局联合调参",
  TitleAuthor: "书名作者替换内容分",
  NoShrink: "无收缩协同",
};
const selected = computed(() =>
  task.value === 2 ? d.value.cold.sparse : d.value.cold.results,
);
const rows = computed<any[]>(() => {
  if (!d.value) return [];
  if (task.value === 1) {
    const runs = d.value.warm.runs;
    return ["Pop", "ItemCF", "BPR", "LightGCN"].map((name) => {
      const g = runs.filter((x: any) => x.name === name);
      const mean = (key: string) =>
        g.reduce((a: number, b: any) => a + b[key], 0) / g.length;
      return {
        model: name,
        ndcg: mean("ndcg"),
        recall: mean("recall"),
        coverage: mean("coverage"),
        n: g.length,
      };
    });
  }
  return selected.value.filter(
    (r: any) =>
      r.k === k.value &&
      (task.value === 3
        ? ["ItemCF", "Fixed", "N", "NH", "NoShrink", "TitleAuthor", "Adaptive","Global","ByCount","BySupport"]
        : ["Pop", "ItemCF", "NoShrink", "Fixed", "Adaptive", d.value.validation.selected]
      ).includes(r.model),
  );
});
const board = computed(()=>d.value?.validation.leaderboard?.map((r:any)=>({...r,test:d.value.cold.leaderboard.find((v:any)=>v.model===r.model)})) || []);
const pct = (x: number) => (100 * x).toFixed(2) + "%";
const ci = computed(() =>
  d.value.cold.bootstrap.find((b: any) => b.k === k.value && b.ref === "Fixed"),
);
let chart: ec.ECharts | undefined;
const colors = [
  "#126055",
  "#d5733e",
  "#6d79b6",
  "#91a657",
  "#b7788a",
  "#4f859d",
  "#d5aa51",
];
function draw() {
  if (!plot.value || !d.value) return;
  if (!chart) chart = ec.init(plot.value);
  let opt: any = {
    color: colors,
    textStyle: { fontFamily: "Microsoft Yahei" },
    grid: { top: 43, left: 65, bottom: 38, right: 24 },
    tooltip: { trigger: "axis" },
    legend: { type: "scroll", top: 0 },
    xAxis: { type: "category", axisLabel: { color: "#545f5b" } },
    yAxis: { type: "value", splitLine: { lineStyle: { color: "#edf0ea" } } },
  };
  if (task.value === 4) {
    opt.xAxis.data = ["1 星", "2 星", "3 星", "4 星", "5 星"];
    opt.series = [{ type: "bar", barMaxWidth: 72, data: d.value.stats.hist }];
    opt.grid.left = 88;
  } else if (task.value === 1 && view.value > 0) {
    const v = view.value === 1 ? "loss" : "valid";
    opt.xAxis.data = Array.from(
      {
        length: Math.max(
          ...d.value.warm.runs.map((r: any) => r.curve?.length || 0),
        ),
      },
      (_, i) => i + 1,
    );
    opt.series = d.value.warm.runs
      .filter((r: any) => r.curve)
      .map((r: any) => ({
        name: r.name + " / " + r.seed,
        type: "line",
        showSymbol: false,
        data: r.curve.map((x: any) => x[v]),
      }));
  } else if (task.value === 1 || task.value === 3) {
    opt.xAxis.data = rows.value.map((r) => r.model);
    opt.series = ["ndcg", "recall", "coverage"].map((key, i) => ({
      type: "bar",
      name: ["NDCG@10", "Recall@10", "覆盖率"][i],
      data: rows.value.map((r) => +r[key].toFixed(4)),
      barMaxWidth: 46,
    }));
  } else if (view.value === 1) {
    opt.xAxis = {
      type: "value",
      name: "覆盖率",
      nameLocation: "middle",
      nameGap: 28,
      axisLabel: { formatter: (v: number) => Math.round(v * 100) + "%" },
    };
    opt.grid.bottom = 55;
    opt.tooltip.trigger = "item";
    opt.series = rows.value.map((r) => ({
      type: "scatter",
      name: names[r.model],
      symbolSize: 16,
      data: [[+r.coverage.toFixed(4), +r.ndcg.toFixed(4)]],
    }));
  } else {
    opt.xAxis.data =
      task.value === 2 ? ["1 本", "3 本"] : ["1 本", "3 本", "10 本"];
    opt.series = rows.value.map((r) => ({
      name: names[r.model],
      type: "line",
      symbolSize: 8,
      lineStyle: { width: r.model === d.value.validation.selected ? 4 : 2 },
      data: selected.value
        .filter((x: any) => x.model === r.model)
        .map((x: any) => +x.ndcg.toFixed(4)),
    }));
  }
  chart.setOption(opt, true);
  chart.resize();
}
const resize = () => chart?.resize();
onMounted(async () => {
  try {
    d.value = await (await fetch("/api/experiments")).json();
    await nextTick();
    draw();
    window.addEventListener("resize", resize);
  } catch {
    err.value = true;
  }
});
onUnmounted(() => {
  chart?.dispose();
  window.removeEventListener("resize", resize);
});
watch([task, k, view], async () => {
  if (task.value >= 5) { chart?.dispose(); chart = undefined; return; }
  await nextTick();
  draw();
});
</script>
<template>
  <div class="heading">
    <h2><ChartNoAxesCombined />实验中心</h2>
    <a class="link" href="/api/experiments" download="BookMind.json"
      ><Download :size="16" />下载指标</a
    >
  </div>
  <p v-if="err">结果读取失败，请确认实验文件完整。</p>
  <template v-if="d">
    <div class="tabs">
      <button
        v-for="(n, i) in tasks"
        :class="{ on: task === i }"
        @click="
          task = i;
          view = 0;
          k = 3;
        "
      >
        {{ n }}
      </button>
    </div>
    <Evidence v-if="task === 5" />
    <section v-else-if="task===6" class="lab">
      <h3>先在验证集选模型，再看测试结果</h3>
      <p>已知 1、3、10 本的 NDCG@10 等权平均。精准推荐按验证集排名选第一名。拓宽书单在排序分数达到收缩协同 97% 的策略中选择书目覆盖率最高者。表格按验证集排序。</p>
      <div class="scroll"><table>
        <thead><tr><th>候选策略</th><th>验证 NDCG</th><th>测试 NDCG</th><th>测试召回率</th><th>测试覆盖率</th></tr></thead>
        <tbody><tr v-for="r in board" :key="r.model" :class="{best:r.model===d.validation.selected}">
          <td>{{names[r.model]}} {{r.model===d.validation.selected?'· 默认':r.model===d.validation.explore?'· 拓宽书单':''}}</td>
          <td>{{r.ndcg.toFixed(5)}}</td><td>{{r.test.ndcg.toFixed(5)}}</td><td>{{pct(r.test.recall)}}</td><td>{{pct(r.test.coverage)}}</td>
        </tr></tbody>
      </table></div>
      <h3>精准推荐的四个参数</h3>
      <p>每档用 {{d.tuning['1'].samples.toLocaleString()}} 位学习读者比较 {{d.validation.gridSize}} 种组合。α、β 分别控制已选书与候选书的热度修正。λ 越大，少数共同读者的证据权重越低。</p>
      <div class="scroll"><table><thead><tr><th>已知书数</th><th>收缩 λ</th><th>已选 α</th><th>候选 β</th><th>协同</th><th>内容</th></tr></thead>
      <tbody><tr v-for="n in ['1','2-4','5+']"><td>{{n}} 本</td><td>{{d.tuning[n].shrink}}</td><td>{{d.tuning[n].alpha}}</td><td>{{d.tuning[n].beta}}</td><td>{{pct(d.tuning[n].w)}}</td><td>{{pct(1-d.tuning[n].w)}}</td></tr></tbody></table></div>
      <template v-if="d.cold.replication"><h3>更换测试读者后的复测</h3>
        <p>从原基础训练组扣除 3,000 人的共同喜欢记录，再学习参数。符合条件的 {{d.cold.replication.users.toLocaleString()}} 人用于复测。以下五种策略使用相同的新划分。</p>
        <div class="scroll"><table><thead><tr><th>策略</th><th>NDCG@10</th><th>覆盖率</th></tr></thead><tbody>
        <tr v-for="r in d.cold.replication.leaderboard"><td>{{names[r.model]}}</td><td>{{r.ndcg.toFixed(5)}}</td><td>{{pct(r.coverage)}}</td></tr></tbody></table></div>
      </template>
    </section>
    <div v-else class="lab">
      <div class="heading">
        <h3>
          {{
            task === 4
              ? "全库评分分布"
              : task === 1
                ? ["已有读者的模型比较", "各轮训练损失", "验证集 NDCG@10"][view]
                : task === 3
                  ? "特征与模块消融"
                  : view
                    ? "覆盖率与 NDCG@10"
                    : "不同偏好数量下的 NDCG@10"
          }}
        </h3>
        <select v-if="task < 3" v-model.number="view" aria-label="图表类型">
          <option
            v-for="(n, i) in task === 1
              ? ['模型比较', '训练损失', '验证曲线']
              : ['排序质量', '质量与覆盖']"
            :value="i"
          >
            {{ n }}
          </option>
        </select>
      </div>
      <p class="hint" v-if="task === 1">
        6,000 名已有读者，按人拆分训练、验证和测试记录。BPR 和 LightGCN 使用
        RecBole 训练，各运行三个种子，按验证集早停。与新读者任务分开比较。
      </p>
      <p class="hint" v-else-if="task !== 4">
        用户隔离，按三个随机种子揭示偏好。{{
          task === 2
            ? "真实稀疏组仅有 2 至 14 条正反馈，样本少，各档人数不同。"
            : "固定十本偏好池，屏蔽全池后对其余书目全排序。"
        }}
      </p>
      <div ref="plot" class="plot"></div>
      <div v-if="task !== 1 && task !== 4" class="tabs">
        <button
          v-for="n in task === 2 ? [1, 3] : [1, 3, 10]"
          :class="{ on: k === n }"
          @click="k = n"
        >
          已知 {{ n }} 本</button
        ><span>{{ rows[0].users.toLocaleString() }} 人</span>
      </div>
      <div class="scroll" v-if="task !== 4">
        <table>
          <thead>
            <tr>
              <th>策略</th>
              <th>NDCG@10</th>
              <th>Recall@10</th>
              <th>书目覆盖率</th>
              <th>{{ task === 1 ? "运行次数" : "非头部曝光" }}</th>
              <th v-if="task !== 1">列表差异度</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :class="{ best: r.model === d.validation.selected }">
              <td>{{ names[r.model] || r.model }}</td>
              <td>{{ r.ndcg.toFixed(5) }}</td>
              <td>{{ r.recall.toFixed(5) }}</td>
              <td>{{ pct(r.coverage) }}</td>
              <td>{{ task === 1 ? r.n : pct(r.tail) }}</td>
              <td v-if="task !== 1">{{ r.diversity.toFixed(4) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="task === 0" class="explain">
        已知 {{ k }} 本时，原自适应相对固定混合的 NDCG@10 差值为
        {{ ci.delta.toFixed(5) }}。按用户配对重采样 1,000 次，95% 区间为 [{{
          ci.ci[0].toFixed(5)
        }}, {{ ci.ci[1].toFixed(5) }}]。覆盖率差值区间为 [{{
          pct(ci.coverageCI[0])
        }}, {{ pct(ci.coverageCI[1]) }}]。
      </p>
      <template v-if="task === 3"
        ><h3>原自适应混合的分组权重</h3>
        <p>
          依次按已知书数、训练支持度和两路 Top-20
          的交并比分组。支持度取喜欢人数加一的对数均值，按训练书目中位数和第 80
          百分位划档。一致度阈值为 0.1。小组不足 100 条观测时回退。
        </p>
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th>偏好数量</th>
                <th>支持度</th>
                <th>一致度</th>
                <th>观测数</th>
                <th>协同权重</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(v, key) in d.policy as Record<string, any>">
                <td>{{ key === "all" ? "全局" : key.split("/")[0] }}</td>
                <td>{{ ["低", "中", "高"][+key.split("/")[1]] || "全部" }}</td>
                <td>{{ ["低", "高"][+key.split("/")[2]] || "全部" }}</td>
                <td>{{ v.samples }}</td>
                <td>{{ pct(v.w) }}</td>
              </tr>
            </tbody>
          </table>
        </div></template
      >
      <template v-if="task === 4"
        ><p>
          共 {{ d.stats.users.toLocaleString() }} 位读者、10,000 本图书、{{
            d.stats.ratings.toLocaleString()
          }}
          条评分。其中四星与五星共
          {{
            d.stats.positive.toLocaleString()
          }}
          条。基础训练、权重学习、验证、测试分别使用 {{ d.stats.base }}、{{
            d.stats.learn
          }}、{{ d.stats.valid }} 和 {{ d.stats.test }} 人。
        </p>
        <template v-if="d.performance"
          ><h3>实验版推荐接口实测</h3>
          <p>每位客户端选定 3 本书，预热 10 次后计时。请求包含前 10 本排序、快照写入和响应解析。P95 表示 95% 的请求在该时间内完成。</p>
          <p v-for="v in d.performance">
            并发 {{ v.concurrency }}，{{ v.requests }} 次请求，P50 为
            {{ v.p50 }} ms，P95 为 {{ v.p95 }} ms，失败 {{ v.errors }} 次。
          </p></template
        ></template
      >
      <p class="hint" v-else>
        NDCG 衡量命中位置，Recall
        衡量隐藏喜欢项的找回比例。覆盖率统计所有书单的去重并集。四星及以上记为喜欢，结果按用户平均。
      </p>
    </div>
  </template>
</template>
