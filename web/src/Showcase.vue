<script setup lang="ts">
import { computed,defineAsyncComponent } from "vue";
import { GitCompareArrows,ChevronRight,LibraryBig,ArrowUpRight,Info } from "lucide-vue-next";
import Cover from "./Cover.vue";
const Lab=defineAsyncComponent(()=>import("./Lab.vue"));
const props=defineProps<{page:number,likes:any[],comparison:any,version:string,choose:()=>void,open:(b:any)=>void,goto:(n:number)=>void}>();
const decision = computed(() => {
  const r = props.comparison?.results[2];
  if (!r?.parameters) return null;
  const fixed = props.comparison.results[1].items;
  return {...r.parameters, weight:Math.round(100*r.weight),
    moved:r.items.filter((b:any,i:number)=>fixed.some((x:any,j:number)=>b.id===x.id && i!==j)).length,
    changed:r.items.filter((b:any)=>!fixed.some((x:any)=>b.id===x.id)).length};
});
function rankDiff(id: number, i: number) {
  const rank = props.comparison.results[0].items.findIndex(
    (b: any) => b.id === id,
  );
  return rank < 0
    ? "新入榜"
    : rank === i
      ? "持平"
      : rank > i
        ? "↑ " + (rank - i)
        : "↓ " + (i - rank);
}
</script>
<template>
    <template v-if="page === 3">
      <div class="heading">
        <h2><GitCompareArrows />推荐对比</h2>
        <button class="link" @click="choose">
          添加喜欢的书<ChevronRight :size="16" />
        </button>
      </div>
      <div v-if="!likes.length" class="empty">
        <LibraryBig />
        <h3>先选一本喜欢的书，再比较三种推荐结果</h3>
        <button class="primary" @click="choose">开始选书</button>
      </div>
      <template v-else-if="comparison">
        <div class="portrait">
          <strong>同一书架 · {{ likes.length }} 本喜欢</strong
          ><button v-for="b in likes.slice(0, 5)" @click="open(b)">
            {{ b.title }}</button
          ><small
            >前 20 本候选交并比
            {{ (comparison.results[2].agreement * 100).toFixed(1) }}%</small
          >
        </div>
        <p class="hint">
          三列使用同一批偏好和排除项。箭头表示相对第一列的名次变化，点击任意图书可查看贡献分。
        </p>
        <details class="weight-info" v-if="decision">
          <summary>精准推荐为什么使用 {{decision.weight}}% 协同？<span>较原自适应新增 {{decision.changed}} 本，{{decision.moved}} 本换位</span></summary>
          <p>当前匹配 {{decision.group}} 本档。用 {{decision.samples.toLocaleString()}} 条学习记录比较 960 组参数，选出前十排序得分最高的一组。验证集决定哪种分组方式上线。</p>
          <p>共同喜欢人数越少，收缩系数 λ = {{decision.shrink}} 的作用越强。已选书热度指数 α = {{decision.alpha}}，候选书热度指数 β = {{decision.beta}}。指数越大，热门书的优势越小。内容相似度占 {{100-decision.weight}}%。</p>
          <a class="link" :href="'/api/snapshots/'+comparison.requestId" download="BookMind-ranking.json">下载本次三列排名与贡献分 ↓</a>
        </details>
        <div class="compare">
          <section v-for="(r, i) in comparison.results" :key="i">
            <h3>{{ ["拓宽书单 · 无收缩协同", "原自适应混合", "精准推荐 · 默认"][i] }}</h3>
            <div class="mix">
              <div :style="{ width: r.weight * 100 + '%' }"></div>
            </div>
            <div class="byline">
              协同 {{ Math.round(100 * r.weight) }}%
              <span>内容 {{ Math.round(100 - 100 * r.weight) }}%</span>
            </div>
            <button
              v-for="(b, j) in r.items as any[]"
              @click="open(b)"
              class="compareBook"
            >
              <b>{{ j + 1 }}</b
              ><Cover :b="b" />
              <div>
                <strong>{{ b.title }}</strong
                ><small>{{ b.writer }}</small>
              </div>
              <em v-if="i">{{ rankDiff(b.id, j) }}</em>
            </button>
          </section>
        </div>
      </template></template
    >
    <Lab v-if="page === 4" />
    <template v-if="page === 5">
      <div class="heading">
        <h2><Info />关于知阅</h2>
        <button class="link" @click="goto(4)">
          实验中心<ArrowUpRight :size="17" />
        </button>
      </div>
      <div class="about">
        <section>
          <h3>从《三体》开始，下一本读什么？</h3>
          <p>选一本喜欢的书，看哪些作品被同一批读者喜欢，再结合题材和作者排出前十。切换到“推荐对比”，可以逐本核对名次和得分。</p>
          <button class="primary" @click="choose">选书体验推荐<ArrowUpRight :size="17" /></button>
          <h3>到读者版体验书架同步</h3>
          <p>读者版的“猜你喜欢”和“换个口味”分别对应精准推荐和拓宽书单。可先用访客书架，注册时再选择合并。用另一个浏览器登录同一账号，即可查看阅读状态、喜欢和评分。</p>
          <a class="link" href="http://127.0.0.1:8618/" target="_blank" rel="noopener">打开读者版<ArrowUpRight :size="17" /></a>
          <p class="muted">两个版本共用推荐算法，书架互相独立。请先在默认端口 8618 启动读者版。</p>
          <h3>为什么默认使用精准推荐？</h3>
          <p>在 12 种候选策略中，按喜欢本数调参的方案在验证集上排名第一。独立测试中，给出 1、3、10 本喜欢的书，三组平均 NDCG@10 为 0.49183，比原自适应混合高 11.70%。</p>
          <button class="link" @click="goto(4)">查看实验与失败案例<ArrowUpRight :size="17" /></button>
        </section>
        <section>
          <h3>一万本书的资料从哪里来？</h3>
          <p><a href="https://github.com/zygmuntz/goodbooks-10k" target="_blank" rel="noopener">Goodbooks-10k</a> 提供书目、评分和标签，扩展书目来自 <a href="https://github.com/malcolmosh/goodbooks-10k-extended" target="_blank" rel="noopener">Goodbooks-10k-extended</a>。共整理 620 个中文主标题，另有 8,385 个参考译名。译名和简介仅用于找书与阅读。</p>
          <p>优先使用本机缓存的封面，其他书目按需加载图片，缺图时显示插画。评分来自原始数据，封面和简介权利归原权利人。</p>
          <p class="muted">原始数据按 <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener">CC BY-SA 4.0</a> 使用。样本偏向热门英文作品，离线结果衡量隐藏偏好的找回情况。模型版本 {{ version }}。</p>
        </section>
      </div>
    </template>
</template>
