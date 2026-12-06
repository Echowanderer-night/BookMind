<script setup lang="ts">
import { computed, ref, watch } from "vue";
const p = defineProps<{ b: any }>();
const loaded = ref(false);
const failed = ref(false);
watch(
  () => p.b.id,
  () => {
    loaded.value = false;
    failed.value = false;
  },
);
function loadedImage(event: Event) {
  const img = event.target as HTMLImageElement;
  if (img.naturalWidth >= 70 && img.naturalHeight >= 95) {
    const ratio = img.naturalWidth / img.naturalHeight;
    if (ratio > 0.79 || ratio < 0.55) {
      img.style.objectFit = "contain";
      img.style.backgroundColor = "#f0ede4";
    }
    loaded.value = true;
  } else failed.value = true;
}
const colors = [
  ["#123045", "#fadd99", "#568891", "#ec974e"],
  ["#eac49a", "#482625", "#a94c31", "#bf6c45"],
  ["#1e5646", "#ffe6aa", "#81ad75", "#edbb61"],
  ["#a93229", "#ffecc0", "#e56942", "#fcc462"],
  ["#f2dfb3", "#1a393b", "#48847d", "#d87536"],
  ["#245483", "#fbf2c8", "#82b9be", "#f6bb67"],
  ["#463350", "#f9dfa9", "#aa7f94", "#ea996b"],
  ["#e8e3d5", "#252525", "#977b50", "#b82f29"],
  ["#154562", "#fff1c4", "#6aa7ae", "#f6b045"],
];
const special: Record<number, number> = {
  2676: 0,
  94: 2,
  80: 5,
  8: 3,
  130: 4,
  126: 1,
  380: 2,
  13: 7,
  7120: 2,
  5: 6,
  11: 1,
  7: 2,
};
const variant = computed(() => special[p.b.id] ?? (p.b.id * 13) % 9);
const c = computed(
  () =>
    colors[
      special[p.b.id] !== undefined
        ? variant.value
        : (p.b.id * 7 + Math.floor(p.b.id / 9)) % colors.length
    ],
);
const title = computed(() =>
  p.b.title.length > 46 ? p.b.title.slice(0, 44) + "…" : p.b.title,
);
const cn = computed(() => /[\u4e00-\u9fff]/.test(title.value));
</script>
<template>
  <div
    class="cover"
    aria-hidden="true"
    :style="{ background: c[0], color: c[1] }"
  >
    <img
      v-if="b.cover && !failed"
      :key="b.id"
      :src="b.cover"
      :class="{ visible: loaded }"
      referrerpolicy="no-referrer"
      alt=""
      loading="lazy"
      decoding="async"
      @load="loadedImage"
      @error="failed = true"
    />
    <svg
      v-if="!loaded"
      viewBox="0 0 200 300"
      aria-hidden="true"
      preserveAspectRatio="xMidYMid slice"
    >
      <g :fill="c[1]">
        <circle
          v-for="i in 64"
          :key="i"
          :cx="(i * 131 + b.id) % 201"
          :cy="(i * i * 31 + 13 * i) % 300"
          :r="i % 6 == 1 ? 1 : 0.45"
          opacity=".55"
        />
      </g>
      <g v-if="variant === 0 || variant === 6">
        <g fill="none" :stroke="c[2]" stroke-width=".7">
          <ellipse
            v-for="i in 7"
            :key="i"
            cx="108"
            cy="188"
            :rx="72 + i * 11"
            :ry="22 + i * 5"
            :transform="'rotate(' + (-18 - i * 5) + ' 108 188)'"
          />
        </g>
        <circle cx="103" cy="187" r="38" :fill="c[3]" />
        <circle cx="113" cy="180" r="37" :fill="c[0]" />
        <circle cx="143" cy="140" r="12" :fill="c[1]" />
        <circle cx="72" cy="230" r="7" :fill="c[2]" />
        <path d="M0 284l34-14 27 4 38-21 24 8 28-9 49 21v27H0" :fill="c[2]" />
      </g>
      <g v-else-if="variant === 2">
        <circle cx="110" cy="190" r="55" :fill="c[3]" />
        <path
          v-for="i in 4"
          :key="i"
          d="M0 246L40 213 70 228 131 194 182 222 200 210V325H0Z"
          :transform="'translate(0 ' + (i * 13 - 20) + ')'"
          :fill="i % 2 ? c[2] : c[0]"
        />
        <g
          v-for="i in 26"
          :key="i"
          :transform="
            'translate(' +
            ((i * 73) % 208) +
            ' ' +
            (246 + (i % 6) * 11) +
            ') scale(' +
            (0.35 + (i % 4) * 0.25) +
            ')'
          "
          :fill="i % 3 ? c[0] : c[2]"
        >
          <path d="M0 0v-60l-13 34 6-2-13 21 37 1-11-24 6 2L0-60z" />
        </g>
        <g :fill="c[1]">
          <path
            v-for="i in 6"
            :key="i"
            :transform="
              'translate(' +
              (35 + i * 19) +
              ' ' +
              (134 - (i % 3) * 11) +
              ') rotate(' +
              i * 50 +
              ')'
            "
            d="M0 0q-18-13-12-1l12 2q14 8 8-3z"
          />
        </g>
      </g>
      <g v-else-if="variant === 5">
        <circle cx="108" cy="269" r="72" :fill="c[2]" />
        <circle cx="121" cy="279" r="68" :fill="c[0]" />
        <g :fill="c[1]">
          <path
            v-for="i in 9"
            :key="i"
            d="M0-6L1-1 5 0 1 1 0 6-1 1-5 0-1-1Z"
            :transform="
              'translate(' +
              ((i * 47) % 193) +
              ' ' +
              (115 + ((i * i * 7) % 86)) +
              ')'
            "
          />
        </g>
        <path
          fill="#f3ba50"
          d="M101 164l-9-9 3 1-4-12 8 4 2-6 5 5 6-7 1 12 6 4-9 7z"
        />
        <path d="M98 165l-8 25 22 1-5-28" :fill="c[1]" />
        <path d="M95 164q-29 10-43-12 18 11 47 7" fill="#eb7632" />
        <path d="M96 189v10m11-10v9" :stroke="c[3]" stroke-width="3" />
      </g>
      <g v-else-if="variant === 4 || variant === 8">
        <circle cx="120" cy="179" r="44" :fill="c[3]" />
        <path
          d="M45 177q7-9 14-4 1-8 12-9M60 147q8-6 12-2 3-8 10-8"
          fill="none"
          :stroke="c[1]"
          stroke-width="2"
        />
        <path
          d="M56 194h66l-14 13H71ZM85 193v-50l-23 46h20m6-34 23 35H88Z"
          :fill="c[1]"
        />
        <g v-for="i in 12" :key="i">
          <path
            d="M-22 203q18-15 42 0t42 0 42 0 42 0 42 0 42 0v112H-22"
            :transform="'translate(' + ((i % 2) * 14 - 7) + ' ' + i * 10 + ')'"
            :fill="i % 2 ? c[2] : c[1]"
          />
        </g>
      </g>
      <g v-else-if="variant === 3">
        <circle cx="102" cy="194" r="59" :fill="c[1]" />
        <path
          d="M96 260q-47-13-49-52l34 8-14-28 23 8 3-21 12 5q-5-40 47-45l-4 19 25-4-20 19q-18 22-9 41z"
          :fill="c[0]"
        />
        <path
          v-for="i in 19"
          :key="i"
          d="M0 0q-9-31 0-64Q9-28 0 0"
          :transform="
            'translate(' +
            (i * 12 - 12) +
            ' 309) rotate(' +
            ((i % 5) * 6 - 18) +
            ')'
          "
          :fill="c[3]"
        />
      </g>
      <g v-else-if="variant === 7">
        <circle cx="103" cy="189" r="62" :fill="c[3]" />
        <path d="M16 192Q100 89 192 192Q100 279 16 192" :fill="c[1]" />
        <circle cx="102" cy="190" r="34" :fill="c[0]" />
        <circle cx="102" cy="190" r="21" />
        <circle cx="94" cy="179" r="6" fill="white" />
      </g>
      <g v-else>
        <circle cx="123" cy="169" r="42" fill="#fff0b9" />
        <path d="M0 205q107-5 160-51l40-15v161H0" :fill="c[3]" />
        <path d="M0 173q67 10 107 46t93 9v72H0" :fill="c[2]" />
        <path d="M0 259q91 11 200-63v104H0" :fill="c[1]" />
        <path d="M127 227l4-18 5 3 2 15z" fill="#211e26" />
      </g>
    </svg>
    <div
      v-if="!loaded"
      class="letter"
      :style="{
        fontSize:
          (cn ? (title.length < 6 ? 14 : 10) : title.length < 20 ? 10 : 7.2) +
          'cqw',
      }"
    >
      {{ title }}<small>{{ b.writer }}</small>
    </div>
  </div>
</template>
<style scoped>
.cover {
  container-type: inline-size;
  position: relative;
  aspect-ratio: 2/3;
  isolation: isolate;
  border-radius: 2px 5px 5px 2px;
  box-shadow:
    1px 2px 1px #fff,
    2px 3px 0 #c3bca8,
    3px 7px 12px #182e2624;
  overflow: hidden;
}
.cover img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: fill;
  opacity: 0;
}
.cover img.visible {
  opacity: 1;
}
.cover:has(img.visible):after {
  display: none;
}
.cover:after,
.cover svg {
  content: "";
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
.cover:after {
  background:
    linear-gradient(
      90deg,
      #0b05033b,
      transparent 2%,
      #ffffff27 3%,
      #0002 5%,
      transparent 7%,
      transparent 96%,
      #fff1 100%
    ),
    url(/noise.svg);
  mix-blend-mode: overlay;
}
.letter {
  position: absolute;
  top: 15.5%;
  left: 9%;
  width: 84%;
  text-align: center;
  font:
    700 13cqw/1.28 Georgia,
    "STSong",
    "SimSun",
    serif;
  text-wrap: balance;
  overflow-wrap: anywhere;
}
small {
  color: inherit;
  display: block;
  font:
    500 5.2cqw/1.35 Georgia,
    "Microsoft Yahei",
    serif;
  margin-top: 5cqw;
  letter-spacing: 0.1em;
}
</style>
