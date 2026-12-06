<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { Download, Check } from "lucide-vue-next";
const data = ref<any>(), failed = ref(false), k = ref(3), example = ref(0);
const row = computed(() => data.value?.cases[k.value][example.value]);
const refModel = computed(() => data.value?.summary.Adaptive);
const f = (v:number) => v.toFixed(5);
onMounted(async () => {
  try {
    const res = await fetch('/audit.json', {cache:'no-store'});
    if (!res.ok) throw Error();
    data.value = await res.json();
  } catch { failed.value = true; }
});
</script>
<template>
<section class="lab audit" v-if="row">
  <div class="heading">
    <h3>联合调参后，哪些书进入了前十？</h3>
    <a class="link" href="/audit.json" download="BookMind-audit.json"><Download :size="16"/>下载复核样本</a>
  </div>
  <div class="controls">
    <div class="tabs">
      <button v-for="n in [1,3,10]" :key="n" :class="{on:k===n}" @click="k=n">已知 {{ n }} 本</button>
    </div>
    <div class="tabs">
      <button v-for="(name,i) in ['提升案例','退步案例']" :key="i" :class="{on:example===i}" @click="example=i">{{ name }}</button>
    </div>
  </div>
  <p class="seeds"><b>已知喜欢</b>　{{row.likes.map((b:any)=>b.title).join('、')}}</p>
  <div class="meta">种子 42 · 测试序号 {{row.row}} · 隐藏高分书 {{row.hidden}} 本　<span>✓ 命中隐藏的四星或五星书目</span></div>
  <div class="duo">
    <section v-for="(m,j) in row.methods" :key="j" class="method">
      <header><b>{{j===0?'原自适应':'精准推荐'}}</b><span>协同 {{Math.round(100*m.weight)}}%</span></header>
      <div class="metric">NDCG@10 <b>{{f(m.ndcg)}}</b> · 命中 {{m.items.filter((b:any)=>b.hit).length}} 本</div>
      <div v-for="(b,i) in m.items" :key="b.id" class="entry" :class="{hit:b.hit}">
        <small>{{Number(i)+1}}</small><span :title="b.title">{{b.title}}</span>
        <Check v-if="b.hit" aria-label="命中" :size="16"/>
      </div>
    </section>
  </div>
  <p class="hint">只用已知偏好打分，排序前排除整个十本偏好池。命中位置越靠前，得分越高。未命中表示没有对应的高分记录。这里特意选取变化明显的个例，整体效果见下方。</p>
  <h3>在 {{data.users.toLocaleString()}} 名读者中，谁从联合调参中获益？</h3>
  <p>与原自适应相比，<b>{{refModel.better.toLocaleString()}} 人提高</b>，{{refModel.worse.toLocaleString()}} 人降低，{{refModel.equal}} 人持平。平均 NDCG@10 差值为 {{f(refModel.delta)}}，95% 区间为 [{{f(refModel.ci[0])}}, {{f(refModel.ci[1])}}]。这里统计每位读者的平均变化，个别读者仍可能退步。</p>
  <p class="hint">每人先平均三个随机种子和三个偏好档，再按读者配对重采样 1,000 次。五种策略共复核 {{data.total.toLocaleString()}} 份前十书单。运行 python -m offline.audit 可从排名文件重算。</p>
</section>
<p v-else>{{failed?'复核数据未找到，请运行 python -m offline.audit。':'正在读取书单…'}}</p>
</template>
<style scoped>
.controls,.method header,.meta{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.controls .tabs{margin:0}
.meta,.metric,.method header span{color:var(--muted);font-size:14px}
.meta span,.hit{color:var(--green);font-weight:600}
.duo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;margin:16px 0}
.method header{font-size:17px}
.method header,.metric{position:static;background:none;border:none;height:auto;padding:0 6px}
.metric{margin:4px 0 10px;font-variant-numeric:tabular-nums}
.entry{display:flex;align-items:center;padding:5px 10px;border-bottom:1px solid var(--line);gap:8px;min-height:35px}
.entry small{width:20px;color:var(--muted);font-variant-numeric:tabular-nums}
.entry span{flex:1;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.hit{background:#e8f4eb}
.seeds{overflow-wrap:anywhere}
@media(max-width:670px){.duo{grid-template-columns:1fr}.controls{gap:6px}.entry span{white-space:normal;overflow-wrap:anywhere}.controls .tabs{max-width:100%}}
</style>
