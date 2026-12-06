<script setup lang="ts">
import {
  computed,
  ref,
  onMounted,
  watch,
  nextTick,
  defineAsyncComponent,
} from "vue";
import {
  Search,
  Link2,
  Eye,
  ArrowUp,
  Heart,
  Star,
  X,
  ChevronRight,
  ChevronLeft,
  BookOpen,
  LibraryBig,
  RefreshCw,
  Check,
  ArrowRight,
  Bookmark,
  Undo2,
  Settings2,
  BookCheck,
  EyeOff,
  GitCompareArrows,
  Leaf,
  Sun,
  UserRound,
} from "lucide-vue-next";
import Cover from "./Cover.vue";
const Account =
  import.meta.env.MODE !== "showcase"
    ? defineAsyncComponent(() => import("./Account.vue"))
    : null;
const username = ref(""),
  shelfKey = ref(""),
  accountError = ref(""),
  authBusy = ref(false),
  showTranslation = ref(false),
  longSummary = ref(false);
import { notes } from "./notes";
const demo = import.meta.env.MODE === "showcase";
const Showcase = demo
  ? defineAsyncComponent(() => import("./Showcase.vue"))
  : null;
const nav = demo
  ? ["发现", "图书馆", "我的书架", "推荐对比", "实验中心", "关于项目"]
  : ["发现", "图书馆", "我的书架"];
const routes = demo
  ? ["home", "library", "shelf", "compare", "lab", "about"]
  : ["home", "library", "shelf"];
const page = ref(0),
  profile = ref<any>({ marks: {}, books: [], genres: [] }),
  recommendations = ref<any>({ items: [] }),
  comparison = ref<any>(null),
  ready = ref(false);
const error = ref(""),
  message = ref(""),
  showUndo = ref(false),
  busy = ref(false),
  modal = ref(""),
  detail = ref<any>(null),
  dialog = ref<HTMLDialogElement>(),
  query = ref(""),
  q = ref(""),
  genre = ref(""),
  index = ref(1),
  results = ref<any>({ items: [], total: 0 });
const pickSearch = ref(""),
  picks = ref<any[]>([]),
  picked = ref<any[]>([]),
  tags = ref<string[]>([]),
  shelf = ref("全部"),
  batch = ref(0),
  genreList = ref<string[]>([]),
  version = ref(""),
  curated = ref<any[]>([]),
  newIds = ref<number[]>([]);
const hot = ref<any[]>([]);
const initial = [
  2676, 94, 80, 8, 130, 126, 380, 13, 5, 11, 7, 162, 43, 276, 54, 55, 141, 109,
  2205, 8107, 213, 45, 10, 4,
];
const sample = initial.slice(0, 12);
let timer: any,
  seq = 0,
  pickSeq = 0;
function shelfHeaders(): Record<string, string> {
  return shelfKey.value
    ? {
        "X-Shelf-Key": shelfKey.value,
        "X-Shelf-Rev": String(profile.value.rev),
      }
    : {};
}
async function api(url: string, body?: any) {
  const r = await fetch(
    "/api/" + url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", ...shelfHeaders() },
          body: JSON.stringify(body),
        },
  );
  if (!r.ok) {
    const x = await r.json().catch(() => ({}));
    const messages: Record<number, string> = {
      401: "暂时无法读取书架，请刷新后重试。",
      409: "书架有新变化，请刷新后重试。",
      422: "请检查输入，再试一次。",
    };
    throw Object.assign(
      new Error(
        (demo || url.startsWith("account/")) && typeof x.detail === "string"
          ? x.detail
          : messages[r.status] || "暂时无法完成操作，请稍后重试。",
      ),
      { readerSafe: true, code: r.status },
    );
  }
  return r.json();
}
function warn(e: any) {
  error.value =
    demo || e.readerSafe ? e.message : "暂时无法加载书单，请稍后重试。";
}
function toast(s: string, undo = false) {
  clearTimeout(timer);
  message.value = s;
  showUndo.value = undo;
  timer = setTimeout(() => (message.value = ""), 5500);
}
const positive = (m: any) => !!m?.liked;
const marked = (id: number) => profile.value.marks[id];
const likes = computed(() =>
  profile.value.books.filter((b: any) => positive(marked(b.id))),
);
const personalized = computed(
  () => likes.value.length || profile.value.genres.length,
);
const labels: Record<string, string> = {
  like: "喜欢",
  want: "想读",
  read: "已读",
  hide: "已屏蔽",
  rate: "已评分",
  unlike: "取消喜欢",
  unrate: "清除评分",
  unstatus: "取消阅读状态",
  unhide: "取消屏蔽",
};
const primaryGenres = [
  "科幻",
  "经典",
  "奇幻",
  "推理",
  "历史",
  "爱情",
  "冒险",
  "心理",
  "成长",
];
const shelfQuery = ref("");
const shelfNames = ["全部", "喜欢", "想读", "已读", "已评分", "已屏蔽"];
function markText(m: any) {
  if (!m) return "";
  if (m.hidden) return "已屏蔽";
  return [
    labels[m.status],
    m.liked ? "喜欢" : "",
    m.rating ? m.rating + " 星" : "",
  ]
    .filter(Boolean)
    .join(" · ");
}
const shelfGroups = computed(() => {
  const groups: Record<string, any[]> = Object.fromEntries(
    shelfNames.map((n) => [n, []]),
  );
  for (const b of [...profile.value.books].reverse()) {
    const m = marked(b.id);
    if (m.hidden) {
      groups["已屏蔽"].push(b);
      continue;
    }
    groups["全部"].push(b);
    if (m.liked) groups["喜欢"].push(b);
    if (m.rating) groups["已评分"].push(b);
    if (m.status) groups[labels[m.status]].push(b);
  }
  return groups;
});
const shelfBooks = computed(() => {
  const list = shelfGroups.value[shelf.value];
  const needle = shelfQuery.value.trim().toLowerCase();
  return needle
    ? list.filter((b) =>
        [b.title, b.original, b.writer, b.author].some((v) =>
          v.toLowerCase().includes(needle),
        ),
      )
    : list;
});
const portrait = computed(() => {
  const tags: Record<string, number> = {};
  for (const b of likes.value)
    for (const g of b.tags.slice(0, 3)) tags[g] = (tags[g] || 0) + 1;
  return Object.entries(tags)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5);
});
const available = (b: any) => !marked(b.id);
const featured = computed(() => {
  const books = curated.value.filter(available);
  for (const b of hot.value) {
    if (books.length >= initial.length) break;
    if (available(b) && !books.some((x) => x.id === b.id)) books.push(b);
  }
  return books;
});
const batchSize = computed(() => (personalized.value ? (demo ? 10 : 12) : 6));
const pool = computed(() =>
  personalized.value ? recommendations.value.items : featured.value,
);
const batchCount = computed(() =>
  Math.max(1, Math.ceil(pool.value.length / batchSize.value)),
);
const first = computed(() =>
  pool.value.slice(
    batch.value * batchSize.value,
    (batch.value + 1) * batchSize.value,
  ),
);
const chart = computed(() =>
  hot.value
    .filter(
      (b) =>
        available(b) && (demo || !first.value.some((x: any) => x.id === b.id)),
    )
    .slice(0, 6),
);
const cards = computed(() =>
  page.value === 0
    ? first.value
    : page.value === 1
      ? results.value.items
      : shelfBooks.value,
);
const sort = ref("popular"),
  loading = ref(false),
  searchBox = ref<HTMLInputElement>();
const pageCount = computed(() =>
  Math.max(1, Math.ceil(results.value.total / 24)),
);
const pageNumbers = computed(() => {
  const count = Math.min(5, pageCount.value);
  const start = Math.max(
    1,
    Math.min(index.value - 2, pageCount.value - count + 1),
  );
  return Array.from({ length: count }, (_, i) => start + i);
});
function goto(n: number) {
  const hash =
    n === 1
      ? libraryHash(q.value, genre.value, sort.value, index.value)
      : n === 2 && shelf.value !== "全部"
        ? "shelf?tab=" + encodeURIComponent(shelf.value)
        : routes[n];
  navigate(hash);
}
function navigate(hash: string) {
  if (location.hash === "#" + hash) {
    query.value = page.value === 1 ? q.value : "";
    window.scrollTo(0, 0);
    return;
  }
  history.replaceState({ ...history.state, scroll: scrollY }, "");
  history.pushState(null, "", "#" + hash);
  route();
}
function libraryHash(keyword = "", tag = "", order = "popular", num = 1) {
  const params = new URLSearchParams();
  if (keyword) params.set("q", keyword);
  if (tag) params.set("genre", tag);
  if (order !== "popular") params.set("sort", order);
  if (num !== 1) params.set("page", String(num));
  return "library" + (params.size ? "?" + params : "");
}
function reason(b: any) {
  if (!demo) {
    if (b.seedName) {
      if (b.sameAuthor) return "和你喜欢的《" + b.seedName + "》出自同一位作者";
      if (b.source === "content" && b.genre)
        return "和《" + b.seedName + "》一样，也有" + b.genre + "元素";
      if (b.source === "cf")
        return "喜欢《" + b.seedName + "》的读者也喜欢这本书";
      return "和你喜欢的《" + b.seedName + "》题材相近";
    }
    if (b.source === "genre") {
      const shared = b.tags.filter((g: string) =>
        profile.value.genres.includes(g),
      );
      return shared.length
        ? "符合你喜欢的" + shared.join("、") + "题材"
        : "根据你选择的题材推荐";
    }
    return "许多读者给了这本书好评";
  }
  if (b.source === "cf")
    return (
      "与你喜欢的《" + b.seedName + "》有 " + b.common + " 位共同喜欢的读者"
    );
  if (b.source === "content")
    return (
      "与《" +
      b.seedName +
      "》" +
      (b.sameAuthor ? "出自同一作者" : "同属" + b.genre + "题材")
    );
  return b.source === "genre"
    ? "符合你选择的题材"
    : "根据训练读者的高分次数推荐";
}
const goal = ref("precision");
function saveGoal(value: string) {
  if (!demo)
    try {
      localStorage.setItem("readerGoal", value);
    } catch {}
}
function toTop() {
  window.scrollTo(0, 0);
}
const scrolled = ref(false);
onMounted(() =>
  window.addEventListener(
    "scroll",
    () => {
      scrolled.value = scrollY > 650;
    },
    { passive: true },
  ),
);
let requestSeq = 0;
async function switchGoal(next: string) {
  if (goal.value === next || busy.value) return;
  const previous = goal.value;
  busy.value = true;
  goal.value = next;
  try {
    await update();
    saveGoal(next);
  } catch (e) {
    goal.value = previous;
    warn(e);
  } finally {
    busy.value = false;
  }
}
async function update() {
  const token = ++requestSeq;
  const x = await api(
    "recommendations?goal=" + goal.value + (demo ? "" : "&k=36"),
  );
  if (token !== requestSeq) return;
  if (x.rev !== profile.value.rev) return;
  const before = recommendations.value.items.map((b: any) => b.id);
  recommendations.value = x.results[0];
  batch.value = 0;
  newIds.value = before.length
    ? x.results[0].items
        .filter((b: any) => !before.includes(b.id))
        .map((b: any) => b.id)
    : [];
  if (page.value === 3) await compare();
}
async function compare() {
  const x = await api("compare", {});
  if (x.rev === profile.value.rev) comparison.value = x;
}
async function boot(reset = false) {
  try {
    const s = await api("sessions?reset=" + reset, {});
    if (reset) {
      goal.value = "precision";
      saveGoal("precision");
      q.value = genre.value = query.value = "";
      sort.value = "popular";
      index.value = 1;
    } else if (!demo)
      try {
        goal.value =
          localStorage.getItem("readerGoal") === "explore"
            ? "explore"
            : "precision";
      } catch {}
    profile.value = s;
    username.value = s.username || "";
    shelfKey.value = s.key || "";
    genreList.value = s.genresAll;
    version.value = s.available ? s.version || "ready" : "fallback";
    if (!curated.value.length)
      curated.value = (await api("books?ids=" + initial.join(","))).items;
    hot.value = (await api("books?size=60")).items;
    await update();
    ready.value = true;
    if (reset) {
      shelf.value = "全部";
      modal.value = "";
      comparison.value = null;
      goto(0);
      toast("已清空书架和阅读偏好");
    }
  } catch (e) {
    warn(e);
  }
}
async function search() {
  const n = ++seq;
  loading.value = true;
  try {
    const r = await api(
      "books?" +
        new URLSearchParams({
          q: q.value,
          genre: genre.value,
          sort: sort.value,
          page: String(index.value),
        }),
    );
    if (n !== seq) return;
    results.value = r;
    if (index.value > pageCount.value) {
      index.value = pageCount.value;
      history.replaceState(
        null,
        "",
        "#" + libraryHash(q.value, genre.value, sort.value, index.value),
      );
      if (r.total) await search();
    }
  } catch (e) {
    if (n === seq) warn(e);
  } finally {
    if (n === seq) loading.value = false;
  }
}
const hints = ref<any[]>([]),
  activeHint = ref(-1),
  focused = ref(false);
let searchTimer: ReturnType<typeof setTimeout>,
  hintSeq = 0;
function dismissHints() {
  focused.value = false;
  activeHint.value = -1;
  hints.value = [];
  ++hintSeq;
  clearTimeout(searchTimer);
}
watch([query, focused], () => {
  const term = query.value.trim(),
    n = ++hintSeq;
  clearTimeout(searchTimer);
  activeHint.value = -1;
  hints.value = [];
  if (!focused.value || !term) return;
  searchTimer = setTimeout(async () => {
    try {
      const r = await api("books?size=5&q=" + encodeURIComponent(term));
      if (n === hintSeq) hints.value = r.items;
    } catch {
      /* Full search remains available. */
    }
  }, 180);
});
function moveHint(step: number) {
  if (!hints.value.length) return;
  activeHint.value =
    activeHint.value === -1 && step < 0
      ? hints.value.length - 1
      : (activeHint.value + step + hints.value.length) % hints.value.length;
}
function find() {
  if (activeHint.value >= 0 && hints.value[activeHint.value])
    return open(hints.value[activeHint.value]);
  dismissHints();
  searchBox.value?.blur();
  navigate(libraryHash(query.value.trim()));
}
function clearSearch() {
  query.value = "";
  dismissHints();
  if (page.value === 1 && q.value)
    navigate(libraryHash("", genre.value, sort.value));
  searchBox.value?.focus();
}
function filter(g: string) {
  navigate(libraryHash(q.value, g, sort.value));
}
function paginate(num: number) {
  navigate(libraryHash(q.value, genre.value, sort.value, num));
}
function selectTab(name: string) {
  shelf.value = name;
  goto(2);
}
let pathNow = "",
  routeSeq = 0;
async function route() {
  const token = ++routeSeq;
  dismissHints();
  const [name, raw] = location.hash.slice(1).split("?");
  if (name && !routes.includes(name)) history.replaceState(null, "", "#home");
  const params = new URLSearchParams(routes.includes(name) ? raw : "");
  const target = Math.max(0, routes.indexOf(name));
  const id = Number(params.get("book"));
  params.delete("book");
  const path = routes[target] + "?" + params;
  const changed = pathNow !== path;
  pathNow = path;
  const scroll = history.state?.scroll ?? 0;
  if (!id) modal.value = "";
  page.value = target;
  document.title = nav[target] + " · 知阅 BookMind";
  if (changed) {
    ++seq;
    loading.value = false;
    if (target === 1) {
      q.value = (params.get("q") || "").slice(0, 100);
      genre.value = (params.get("genre") || "").slice(0, 40);
      const order = params.get("sort") || "";
      sort.value = ["rating", "year"].includes(order) ? order : "popular";
      index.value = Math.max(
        1,
        Math.min(417, Math.floor(Number(params.get("page"))) || 1),
      );
    }
    shelfQuery.value = "";
    if (target === 2)
      shelf.value = shelfNames.find((n) => n === params.get("tab")) || "全部";
    query.value = target === 1 ? q.value : "";
    window.scrollTo(0, 0);
  }
  try {
    if (changed && target === 1) await search();
    if (changed && target === 3 && ready.value) await compare();
    if (token !== routeSeq) return;
    if (id && Number.isInteger(id) && id > 0 && id <= 10000)
      await loadDetail({ id }, token);
    if (
      token === routeSeq &&
      (changed || (!id && history.state?.scroll != null))
    ) {
      await nextTick();
      window.scrollTo(0, scroll);
    }
  } catch (e) {
    warn(e);
  }
}
onMounted(async () => {
  history.scrollRestoration = "manual";
  window.addEventListener("popstate", route);
  await boot();
  await route();
  if (!demo) {
    window.addEventListener("focus", syncShelf);
    document.addEventListener("visibilitychange", syncShelf);
    window.setInterval(syncShelf, 5000);
  }
});
watch(modal, async (v) => {
  accountError.value = "";
  await nextTick();
  if (v) {
    dialog.value?.showModal();
    if (dialog.value) dialog.value.scrollTop = 0;
  } else dialog.value?.close();
  document.body.style.overflow = v ? "hidden" : "";
});
function choose() {
  picked.value = [];
  tags.value = [...profile.value.genres];
  pickSearch.value = "";
  picks.value = [];
  modal.value = "choose";
  getPicks();
}
async function getPicks() {
  const n = ++pickSeq;
  try {
    const data = await api(
      "books?size=12&" +
        (pickSearch.value.trim()
          ? "q=" + encodeURIComponent(pickSearch.value.trim())
          : "ids=" + sample.join(",")),
    );
    if (n === pickSeq)
      picks.value = pickSearch.value.trim()
        ? data.items.filter((b: any) => !positive(marked(b.id)))
        : data.items.filter(available);
  } catch (e) {
    warn(e);
  }
}
let debounce: any;
watch(pickSearch, () => {
  clearTimeout(debounce);
  debounce = setTimeout(getPicks, 180);
});
function toggle(b: any) {
  const i = picked.value.findIndex((x) => x.id === b.id);
  if (i >= 0) picked.value.splice(i, 1);
  else if (picked.value.length < 10) picked.value.push(b);
}
function closeModal() {
  if (modal.value === "detail") {
    if (history.state?.bookOverlay) {
      history.back();
      return;
    }
    const url = new URL(location.href);
    const [name, raw] = url.hash.slice(1).split("?");
    const params = new URLSearchParams(raw);
    params.delete("book");
    history.replaceState(
      null,
      "",
      "#" + (name || "home") + (params.size ? "?" + params : ""),
    );
  }
  modal.value = "";
  document.title = nav[page.value] + " · 知阅 BookMind";
}
async function loadDetail(b: any, token: number) {
  const r = await api("books/" + b.id);
  if (token !== routeSeq) return;
  const rec =
    page.value === 0
      ? recommendations.value.items.find((item: any) => item.id === b.id)
      : null;
  detail.value = { ...r, ...rec, ...b };
  modal.value = "detail";
  document.title = r.title + " · 知阅 BookMind";
  await nextTick();
  if (dialog.value) dialog.value.scrollTop = 0;
}
async function open(b: any) {
  dismissHints();
  searchBox.value?.blur();
  const token = ++routeSeq;
  const existing = modal.value === "detail";
  try {
    await loadDetail(b, token);
    if (token !== routeSeq) return;
    const [name, raw] = location.hash.slice(1).split("?");
    const params = new URLSearchParams(raw);
    params.set("book", b.id);
    const hash = "#" + (name || "home") + "?" + params;
    if (existing) history.replaceState(history.state, "", hash);
    else {
      history.replaceState({ ...history.state, scroll: scrollY }, "");
      history.pushState({ bookOverlay: true }, "", hash);
    }
  } catch (e) {
    warn(e);
  }
}
const shareStatus = ref("");
async function copyBook() {
  const link = location.href.split("#")[0] + "#home?book=" + detail.value.id;
  try {
    await navigator.clipboard.writeText(link);
    shareStatus.value = "已复制链接";
  } catch {
    shareStatus.value = link;
  }
}
watch(detail, () => {
  shareStatus.value = "";
  showTranslation.value = false;
  longSummary.value = false;
});
function browse(keyword = "", tag = "") {
  modal.value = "";
  navigate(libraryHash(keyword, tag));
}
async function act(action: string, id = 1, rating = 3) {
  if (busy.value) return;
  busy.value = true;
  try {
    error.value = "";
    const before = personalized.value;
    const event = {
      action,
      id,
      rating,
      ids: picked.value.map((b) => b.id),
      genres: tags.value,
      rev: profile.value.rev,
      event_id: crypto.randomUUID?.() || Date.now().toString(),
    };
    profile.value = await api("feedback", event);
    closeModal();
    if (!likes.value.length) {
      goal.value = "precision";
      saveGoal("precision");
    }
    if (action === "seeds" && page.value !== 3) goto(0);
    await update().catch(warn);
    const prefix =
      action === "undo"
        ? "已撤销"
        : action === "seeds"
          ? "已更新阅读偏好"
          : action === "remove"
            ? "已移出书架"
            : action === "rate"
              ? "已评 " + rating + " 星"
              : "已标记为「" + labels[action] + "」";
    if (!demo) {
      const messages: Record<string, string> = {
        like: "已加入喜欢",
        want: "已加入想读",
        read: "已标为已读",
        hide: "以后不再推荐这本书",
        undo: "已撤销",
        remove: "已移出书架",
        unstatus: "已取消阅读状态",
        unlike: "已取消喜欢",
        unhide: "已取消屏蔽",
        unrate: "已清除评分",
        rate: "已评 " + rating + " 星",
        seeds:
          !picked.value.length && !tags.value.length
            ? "已清除题材偏好"
            : "已更新你的书单",
      };
      const title = profile.value.books.find((b: any) => b.id === id)?.title;
      const bookPrefix =
        action === "like" && title
          ? "《" + (title.length > 16 ? title.slice(0, 15) + "…" : title) + "》"
          : "";
      toast(bookPrefix + (messages[action] || "已保存"), action !== "undo");
      return;
    }
    toast(
      prefix +
        (personalized.value
          ? before
            ? "，前十新增 " + newIds.value.length + " 本"
            : "，专属书单已生成"
          : ""),
      action !== "undo",
    );
  } catch (e) {
    closeModal();
    if (!demo && ((e as any).code === 409 || (e as any).code === 401)) {
      await boot();
      toast("书架已更新，请重新操作");
    } else warn(e);
  } finally {
    busy.value = false;
  }
}
let syncing = false;
async function syncShelf() {
  if (
    !ready.value ||
    demo ||
    document.hidden ||
    syncing ||
    busy.value ||
    authBusy.value
  )
    return;
  syncing = true;
  const previous = shelfKey.value,
    rev = profile.value.rev;
  try {
    const current = await api("account/status");
    if (
      busy.value ||
      authBusy.value ||
      previous !== shelfKey.value ||
      rev !== profile.value.rev
    )
      return;
    if (current.key !== previous) {
      location.reload();
      return;
    }
    if (current.rev !== rev) {
      const s = await api("sessions", {});
      if (
        busy.value ||
        authBusy.value ||
        previous !== shelfKey.value ||
        rev !== profile.value.rev
      )
        return;
      if (s.key !== previous) {
        location.reload();
        return;
      }
      profile.value = s;
      message.value = "";
      showUndo.value = false;
      if (modal.value === "choose") closeModal();
      await update();
      toast("已同步最新书架");
    }
  } catch {
    /* Retry on the next foreground check. */
  } finally {
    syncing = false;
  }
}
async function authenticate(mode: string, form: object) {
  if (authBusy.value || busy.value) return;
  authBusy.value = true;
  accountError.value = "";
  try {
    if (mode === "logout") {
      const res = await fetch("/api/account/login", {
        method: "DELETE",
        headers: shelfHeaders(),
      });
      if (!res.ok) throw new Error();
    } else await api("account/" + mode, form);
    ++requestSeq;
    profile.value = { marks: {}, books: [], genres: [] };
    recommendations.value = { items: [] };
    username.value = shelfKey.value = "";
    message.value = "";
    showUndo.value = false;
    picked.value = [];
    tags.value = [];
    detail.value = null;
    shelf.value = "全部";
    shelfQuery.value = "";
    modal.value = "";
    goal.value = "precision";
    saveGoal("precision");
    ready.value = false;
    error.value = "";
    await boot();
    if (ready.value) {
      goto(mode === "logout" ? 0 : 2);
      toast(
        mode === "logout"
          ? "已退出登录"
          : mode === "register"
            ? "注册成功，书架已同步"
            : "登录成功，书架已同步",
      );
    }
  } catch (e: any) {
    accountError.value = e.readerSafe
      ? e.message
      : "暂时无法完成操作，请稍后重试。";
  } finally {
    authBusy.value = false;
  }
}
function heart(b: any) {
  act(positive(marked(b.id)) ? "unlike" : "like", b.id);
}
</script>
<template>
  <header>
    <div class="wrap bar">
      <button class="brand" @click="goto(0)">
        <img src="/mark.svg" alt="" /><b>知阅</b><span>BookMind</span>
      </button>
      <nav>
        <button
          v-for="(n, i) in nav"
          :key="n"
          :class="{ active: page === i }"
          :aria-current="page === i ? 'page' : undefined"
          @click="goto(i)"
        >
          {{ n }}
        </button>
      </nav>
      <form
        class="search"
        role="search"
        @submit.prevent="find"
        @focusout="
          (e) => {
            if (
              !(e.currentTarget as HTMLElement).contains(
                e.relatedTarget as Node,
              )
            )
              dismissHints();
          }
        "
        @keydown.esc="dismissHints"
      >
        <Search :size="18" /><input
          v-model="query"
          ref="searchBox"
          autocomplete="off"
          enterkeyhint="search"
          @focus="focused = true"
          @input="focused = true"
          @keydown.down.prevent="moveHint(1)"
          @keydown.up.prevent="moveHint(-1)"
          @keydown.enter="
            (e) => {
              if (!e.isComposing) {
                e.preventDefault();
                find();
              }
            }
          "
          aria-autocomplete="list"
          :aria-controls="hints.length ? 'suggestions' : undefined"
          :aria-activedescendant="
            activeHint >= 0 ? 'hint-' + activeHint : undefined
          "
          aria-label="搜索书名或作者"
          placeholder="搜索书名、作者"
          maxlength="100"
        /><button
          v-if="query"
          type="button"
          aria-label="清除搜索"
          @click="clearSearch"
        >
          <X :size="15" />
        </button>
        <div
          v-if="hints.length"
          class="suggestions"
          id="suggestions"
          role="listbox"
          aria-label="推荐搜索结果"
        >
          <button
            v-for="(b, i) in hints"
            :key="b.id"
            type="button"
            :id="'hint-' + i"
            role="option"
            :aria-selected="activeHint === i"
            @mousedown.prevent
            @click="open(b)"
          >
            <Cover :b="b" /><span
              ><strong>{{ b.title }}</strong
              ><small>{{ b.writer }}</small></span
            ><ChevronRight :size="16" />
          </button>
          <button
            class="all-results"
            type="button"
            @mousedown.prevent
            @click="
              activeHint = -1;
              find();
            "
          >
            <Search :size="16" />查看全部搜索结果
          </button>
        </div>
      </form>
      <button
        class="avatar"
        :class="{ accountEntry: !demo }"
        :aria-label="
          demo ? '书架设置' : username ? '账户与书架设置' : '登录与书架设置'
        "
        :title="username || '书架设置'"
        :disabled="busy || !ready"
        @click="modal = 'settings'"
      >
        <UserRound :size="19" /><span v-if="!demo">{{
          username || "登录"
        }}</span>
      </button>
    </div>
  </header>
  <div v-if="version === 'fallback'" class="wrap explain" role="status">
    个性化推荐暂时不可用，先看看这些热门好书吧。
  </div>
  <div v-if="error" class="alert" role="alert">
    {{ error }}
    <button
      @click="
        error = '';
        boot().then(() => {
          if (page === 1) search();
        });
      "
    >
      刷新
    </button>
  </div>
  <main class="wrap" v-if="ready">
    <template v-if="page === 0">
      <div class="hero">
        <div class="heroCopy">
          <h1>{{ personalized ? "你的下一本书" : "下一本，读什么？" }}</h1>
          <p>
            {{
              personalized
                ? likes.length
                  ? "添加喜欢的书，更新你的专属书单。"
                  : "换个题材，看看新的推荐。"
                : "选一本喜欢的书，发现下一本。"
            }}
          </p>
          <button class="primary" @click="choose">
            <BookOpen :size="19" />{{
              demo
                ? personalized
                  ? "调整阅读偏好"
                  : "选书开启推荐"
                : likes.length
                  ? "再选几本喜欢的书"
                  : personalized
                    ? "调整喜好"
                    : "挑选喜欢的书"
            }}<ArrowRight :size="17" />
          </button>
        </div>
      </div>
      <div class="heading">
        <h2>
          <Leaf />{{
            version === "fallback" && personalized
              ? "热门好书"
              : personalized
                ? "为你推荐"
                : "精选书目"
          }}
        </h2>
        <button
          v-if="(!personalized || !demo) && batchCount > 1"
          class="link"
          @click="batch = (batch + 1) % batchCount"
        >
          <RefreshCw :size="16" />换一批
        </button>
        <button v-else-if="demo" class="link" @click="goto(3)">
          <GitCompareArrows :size="18" />对比推荐策略
        </button>
      </div>
      <div class="tabs goals" v-if="likes.length && version !== 'fallback'">
        <button
          :class="{ on: goal === 'precision' }"
          @click="switchGoal('precision')"
          :aria-pressed="goal === 'precision'"
        >
          {{ demo ? "精准推荐" : "猜你喜欢" }}
        </button>
        <button
          :class="{ on: goal === 'explore' }"
          @click="switchGoal('explore')"
          :aria-pressed="goal === 'explore'"
        >
          {{ demo ? "拓宽书单" : "换个口味" }}
        </button>
        <span>{{
          goal === "precision"
            ? likes.length === 1
              ? "因为你喜欢《" + likes[0].title + "》"
              : "根据你喜欢的 " + likes.length + " 本书挑选"
            : "看看口味相近的读者还喜欢什么"
        }}</span>
      </div>
      <p
        v-if="personalized && version !== 'fallback' && (demo || !likes.length)"
        class="hint"
      >
        {{
          likes.length
            ? "依据 " +
              likes.length +
              " 本喜欢的图书生成，点击书封查看推荐理由。"
            : "依据题材 " + profile.genres.join("、") + " 推荐。"
        }}
      </p>
    </template>
    <template v-if="page === 1">
      <div class="heading catalogue">
        <h2><LibraryBig />{{ q ? "“" + q + "” 的搜索结果" : "图书馆" }}</h2>
        <div class="sort-bar">
          <span class="muted" role="status">{{
            loading ? "查找中…" : "共 " + results.total.toLocaleString() + " 本"
          }}</span>
          <select v-model="sort" aria-label="图书排序" @change="filter(genre)">
            <option value="popular">{{ q ? "相关度优先" : "热门优先" }}</option>
            <option value="rating">评分最高</option>
            <option value="year">出版时间最新</option>
          </select>
        </div>
      </div>
      <div class="tabs">
        <button
          :class="{ on: genre === '' }"
          :aria-pressed="!genre"
          @click="filter('')"
        >
          全部</button
        ><button
          v-for="g in primaryGenres"
          :key="g"
          :class="{ on: genre === g }"
          :aria-pressed="genre === g"
          @click="filter(g)"
        >
          {{ g }}
        </button>
        <select
          :value="primaryGenres.includes(genre) ? '' : genre"
          @change="filter(($event.target as HTMLSelectElement).value)"
          aria-label="所有题材"
          :class="{ extraGenre: genre && !primaryGenres.includes(genre) }"
        >
          <option value="" disabled>更多题材</option>
          <option
            v-for="g in genreList.filter((g) => !primaryGenres.includes(g))"
            :key="g"
          >
            {{ g }}
          </option></select
        ><button v-if="q" @click="clearSearch">
          清除关键词 <X :size="14" />
        </button>
      </div>
    </template>
    <template v-if="page === 2">
      <div class="heading">
        <h2><Bookmark />我的书架</h2>
        <button class="link" @click="choose">
          <Settings2 :size="17" />{{
            likes.length ? "添加喜欢的书" : "调整喜好"
          }}
        </button>
      </div>
      <div class="portrait" v-if="likes.length">
        <strong>{{ demo ? "阅读画像" : "喜欢的题材" }}</strong
        ><span v-for="[tag, num] in portrait"
          >{{ tag }} <b>{{ num }}</b> 本</span
        ><small v-if="demo">一本书可以属于多个题材</small>
      </div>
      <div class="shelf-tools">
        <div
          v-if="profile.books.length >= 6 || shelfQuery"
          class="search shelf-search"
        >
          <Search :size="17" /><input
            v-model="shelfQuery"
            aria-label="在书架中查找"
            placeholder="在书架中查找"
            maxlength="100"
          />
          <button
            v-if="shelfQuery"
            aria-label="清除书架搜索"
            @click="shelfQuery = ''"
          >
            <X :size="16" />
          </button>
        </div>
        <div class="tabs shelf-tabs">
          <button
            v-for="n in shelfNames"
            :key="n"
            :aria-label="n"
            :aria-pressed="shelf === n"
            :class="{ on: shelf === n }"
            @click="selectTab(n)"
          >
            {{ n
            }}<span v-if="profile.books.length" aria-hidden="true">{{
              shelfGroups[n].length
            }}</span>
          </button>
        </div>
      </div>
    </template>
    <div v-if="page === 1 && loading" class="grid skeleton" aria-hidden="true">
      <i v-for="i in 12" :key="i"></i>
    </div>
    <div
      class="grid"
      :class="{ catalogCards: !demo && page !== 0 }"
      v-else-if="page <= 2"
    >
      <article v-for="b in cards" :key="b.id">
        <button
          class="book"
          @click="open(b)"
          :title="b.title"
          :aria-label="b.title + '，' + b.writer"
        >
          <Cover :b="b" /><strong>{{ b.title }}</strong>
        </button>
        <div class="byline">
          <span :title="b.writer">{{ b.writer }}</span
          ><em
            ><Star :size="13" fill="currentColor" />{{
              b.rating.toFixed(2)
            }}</em
          >
        </div>
        <button v-if="demo && b.source" class="why" @click="open(b)">
          {{ reason(b) }}
        </button>
        <small class="card-tags" v-if="!demo && b.source">{{
          b.tags.slice(0, 2).join(" · ")
        }}</small>
        <small class="status-line" v-if="page !== 0 && marked(b.id)">{{
          markText(marked(b.id))
        }}</small>
        <button
          v-if="page !== 2 && !marked(b.id)?.hidden"
          :disabled="busy"
          :aria-pressed="positive(marked(b.id))"
          class="heart"
          :class="{ liked: positive(marked(b.id)) }"
          :aria-label="(positive(marked(b.id)) ? '取消喜欢' : '喜欢') + b.title"
          @click="heart(b)"
        >
          <Heart
            :size="17"
            :fill="positive(marked(b.id)) ? 'currentColor' : 'none'"
          />
        </button>
      </article>
    </div>
    <div v-if="page <= 2 && !loading && !cards.length" class="empty">
      <BookOpen />
      <template v-if="page === 2 && shelfQuery.trim()">
        <h3>这个分类下没有匹配的书</h3>
        <button class="primary" @click="shelfQuery = ''">清除书架搜索</button>
      </template>
      <template v-else>
        <h3>
          {{
            page === 1
              ? "没有找到匹配的书"
              : page === 2 && shelf !== "全部"
                ? "还没有「" + shelf + "」的书"
                : "这里还没有图书"
          }}
        </h3>
        <p v-if="page === 1">试试原文书名、作者名，或换一个题材。</p>
        <p v-else-if="page === 2 && shelf === '全部'">
          遇到想读的书，点开书封，选「想读」就能留在这里。
        </p>
        <button
          class="primary"
          @click="
            query = '';
            find();
          "
        >
          浏览全部图书
        </button>
      </template>
    </div>
    <div v-if="page === 1 && !loading && pageCount > 1" class="paging">
      <button
        aria-label="上一页"
        :disabled="index <= 1"
        @click="paginate(index - 1)"
      >
        <ChevronLeft />
      </button>
      <button
        v-for="n in pageNumbers"
        :key="n"
        :aria-current="index === n ? 'page' : undefined"
        @click="paginate(n)"
      >
        {{ n }}
      </button>
      <button
        aria-label="下一页"
        :disabled="index >= pageCount"
        @click="paginate(index + 1)"
      >
        <ChevronRight />
      </button>
      <span>共 {{ pageCount }} 页</span>
    </div>
    <template v-if="page === 0">
      <div class="heading">
        <h2><Sun />读者好评榜</h2>
        <button
          class="link"
          @click="
            query = '';
            find();
          "
        >
          浏览图书馆<ChevronRight :size="17" />
        </button>
      </div>
      <div class="ranked">
        <button v-for="(b, i) in chart" @click="open(b)">
          <b>{{ i + 1 }}</b
          ><Cover :b="b" />
          <div>
            <strong>{{ b.title }}</strong
            ><small>{{ b.writer }}</small>
          </div>
          <ChevronRight :size="17" />
        </button>
      </div>
    </template>
    <Showcase
      v-if="Showcase && page >= 3"
      :page="page"
      :likes="likes"
      :comparison="comparison"
      :version="version"
      :choose="choose"
      :open="open"
      :goto="goto"
    />
  </main>
  <div class="empty" v-else-if="!error">正在整理书架…</div>
  <footer class="wrap">
    <span>知阅 BookMind</span
    ><button v-if="demo" @click="goto(5)">数据来源与项目说明</button>
    <button v-else class="link" @click="modal = 'about'">关于知阅</button>
  </footer>
  <button
    class="to-top"
    v-if="scrolled && !modal && !demo"
    aria-label="回到顶部"
    @click="toTop"
  >
    <ArrowUp :size="20" />
  </button>
  <dialog
    ref="dialog"
    :class="{ accountWindow: !demo && modal === 'settings' }"
    aria-labelledby="dialog-heading"
    @cancel.prevent="closeModal"
    @click.self="closeModal"
  >
    <div class="inside" :class="{ reader: !demo }">
      <button class="close" aria-label="关闭" @click="closeModal"><X /></button>
      <template v-if="modal === 'choose'">
        <h2 id="dialog-heading">你喜欢哪些书？</h2>
        <p class="hint">
          {{
            likes.length
              ? "每次最多添加 10 本。想取消喜欢，可以在书架中点开那本书。"
              : picked.length
                ? "每次最多选 10 本。取消所有选书后，也可以按题材找书。"
                : "选一本喜欢的书，或只选感兴趣的题材。"
          }}
        </p>
        <div class="tabs" v-if="!likes.length && !picked.length">
          <button
            v-for="g in [
              '科幻',
              '奇幻',
              '经典',
              '推理',
              '历史',
              '爱情',
              '成长',
            ]"
            :class="{ on: tags.includes(g) }"
            :aria-pressed="tags.includes(g)"
            @click="
              tags.includes(g) ? tags.splice(tags.indexOf(g), 1) : tags.push(g)
            "
          >
            {{ g }}
          </button>
        </div>
        <form class="search" @submit.prevent="getPicks">
          <Search :size="17" /><input
            v-model="pickSearch"
            maxlength="100"
            placeholder="搜索想添加的书或作者"
            aria-label="选书搜索"
          />
        </form>
        <div v-if="picked.length" class="selection">
          <button
            v-for="b in picked"
            :key="b.id"
            :aria-label="'取消选择' + b.title"
            @click="toggle(b)"
          >
            <span>{{ b.title }}</span
            ><X :size="14" />
          </button>
        </div>
        <div class="pick">
          <button
            v-for="b in picks"
            :key="b.id"
            :aria-pressed="picked.some((x) => x.id === b.id)"
            :disabled="
              picked.length >= 10 && !picked.some((x) => x.id === b.id)
            "
            :class="{ picked: picked.some((x) => x.id === b.id) }"
            @click="toggle(b)"
          >
            <Cover :b="b" /><strong>{{ b.title }}</strong
            ><Check v-if="picked.some((x) => x.id === b.id)" />
          </button>
        </div>
        <p v-if="!picks.length && !pickSearch.trim() && likes.length">
          试试搜索其他书名，继续添加。
        </p>
        <p v-if="!picks.length && pickSearch.trim()">
          没有可添加的书，试试其他书名或作者。
        </p>
        <div class="bottom">
          <span
            >已选 {{ picked.length }} 本{{
              !likes.length && !picked.length && tags.length
                ? " · " + tags.length + " 个题材"
                : ""
            }}</span
          ><button
            class="primary"
            :disabled="
              busy ||
              (!picked.length &&
                (likes.length > 0 || (!tags.length && !profile.genres.length)))
            "
            @click="act('seeds')"
          >
            {{
              !picked.length && !tags.length && profile.genres.length
                ? "清除题材偏好"
                : "生成推荐"
            }}<ArrowRight :size="17" />
          </button>
        </div>
      </template>
      <template v-else-if="modal === 'detail' && detail">
        <div class="detail">
          <Cover :b="detail" />
          <div>
            <h2 id="dialog-heading">{{ detail.title }}</h2>
            <p v-if="detail.alias" class="muted">
              参考译名 · {{ detail.alias }}
            </p>
            <p v-if="detail.original !== detail.title" class="muted">
              {{ detail.original }}
            </p>
            <p>
              <button
                class="author"
                @click="browse(detail.writer)"
                :title="'查看' + detail.writer + '的作品'"
              >
                {{ detail.writer }}
              </button>
              <span class="pubyear" v-if="detail.year"
                >{{
                  Number(detail.year) < 0
                    ? "公元前" + -Number(detail.year)
                    : detail.year
                }}
                年</span
              >
              <span v-if="detail.pages" class="pubyear"
                >{{ detail.pages }} 页</span
              >
              <em>★ {{ detail.rating }} <small>读者评分</small></em>
            </p>
            <div class="tags">
              <button
                v-for="g in detail.tags"
                :key="g"
                @click="browse('', g)"
                :aria-label="'浏览' + g + '图书'"
              >
                {{ g }}
              </button>
            </div>
            <div class="rating" v-if="!marked(detail.id)?.hidden">
              <span>我的评分</span
              ><button
                v-for="n in 5"
                :aria-label="n + ' 星'"
                :aria-pressed="marked(detail.id)?.rating === n"
                :disabled="busy"
                @click="act('rate', detail.id, n)"
              >
                <Star
                  :size="21"
                  :fill="
                    marked(detail.id)?.rating >= n ? 'currentColor' : 'none'
                  "
                />
              </button>
              <button
                class="clear-rating"
                v-if="marked(detail.id)?.rating"
                @click="act('unrate', detail.id)"
              >
                清除评分
              </button>
            </div>
          </div>
        </div>
        <p class="book-note" v-if="notes[detail.id]">
          {{ notes[detail.id] }}
        </p>
        <section
          v-if="detail.summary && !notes[detail.id]"
          class="synopsis"
        >
          <div>
            <b>内容简介</b
            ><button
              type="button"
              class="link"
              v-if="detail.intro"
              @click="showTranslation = !showTranslation"
            >
              {{ showTranslation ? "查看原文" : "中文参考译文" }}
            </button>
          </div>
          <p
            :class="{
              collapsed:
                !longSummary && !showTranslation && detail.summary.length > 230,
            }"
          >
            {{ showTranslation ? detail.intro : detail.summary }}
          </p>
          <button
            class="link"
            v-if="!showTranslation && detail.summary.length > 230"
            @click="longSummary = !longSummary"
          >
            {{ longSummary ? "收起简介" : "展开简介" }}
          </button>
        </section>
        <div class="explain" v-if="detail.source">
          <strong>为什么推荐</strong>
          <p>{{ reason(detail) }}</p>
          <small v-if="demo && detail.seed"
            >协同贡献 {{ detail.cf.toFixed(4) }}　内容贡献
            {{ detail.content.toFixed(4) }}　合计
            {{ detail.score.toFixed(4) }}</small
          >
        </div>
        <div class="actions" :aria-busy="busy">
          <button
            class="primary"
            v-if="marked(detail.id)?.hidden"
            @click="act('unhide', detail.id)"
          >
            <Eye />取消屏蔽
          </button>
          <template v-else>
            <button
              class="primary"
              :aria-pressed="positive(marked(detail.id))"
              @click="heart(detail)"
            >
              <Heart
                :fill="positive(marked(detail.id)) ? 'currentColor' : 'none'"
              />{{ positive(marked(detail.id)) ? "取消喜欢" : "喜欢" }}
            </button>
            <button
              v-for="s in ['want', 'read']"
              :key="s"
              :aria-pressed="marked(detail.id)?.status === s"
              @click="
                act(marked(detail.id)?.status === s ? 'unstatus' : s, detail.id)
              "
            >
              <Check v-if="marked(detail.id)?.status === s" /><Bookmark
                v-else-if="s === 'want'"
              /><BookCheck v-else />{{ labels[s] }}
            </button>
            <button @click="act('hide', detail.id)"><EyeOff />不感兴趣</button>
          </template>
        </div>
        <div class="detail-links">
          <button class="link" @click="copyBook" aria-live="polite">
            <Link2 :size="16" />{{
              shareStatus === "已复制链接" ? shareStatus : "复制书籍链接"
            }}
          </button>
          <button
            v-if="marked(detail.id)"
            class="link remove"
            @click="act('remove', detail.id)"
          >
            移出书架
          </button>
        </div>
        <input
          class="share-fallback"
          aria-label="书籍链接"
          v-if="shareStatus.startsWith('http')"
          :value="shareStatus"
          readonly
          @focus="($event.target as HTMLInputElement).select()"
        />
        <h3 v-if="detail.similar.some(available)">你可能也喜欢</h3>
        <div class="pick related">
          <button
            v-for="b in detail.similar.filter(available)"
            :title="b.title"
            @click="open(b)"
          >
            <Cover :b="b" /><strong>{{ b.title }}</strong>
          </button>
        </div>
      </template>
      <template v-else-if="modal === 'about'">
        <h2 id="dialog-heading">关于知阅</h2>
        <section class="reader-info">
          <h3>从一本喜欢的书开始</h3>
          <p>
            点爱心或给一本书打四星、五星，知阅会参考这本书的题材、作者和其他读者的喜好，为你挑选下一本书。还没有喜欢的书时，也可以先选题材。
          </p>
          <h3>书架与隐私</h3>
          <p>
            登录后，在访问同一知阅服务的浏览器中使用同一账号，即可同步书架、评分和偏好。登录有效期为
            30 天，共用设备上请记得退出。游客记录通过浏览器 Cookie 识别，清除
            Cookie 后可能无法找回。登录时可选择是否将游客记录并入账号。
          </p>
          <h3>书目与评分</h3>
          <p>
            书目与历史评分来自 Zygmunt Zając 的
            <a
              href="https://github.com/zygmuntz/goodbooks-10k"
              target="_blank"
              rel="noopener noreferrer"
              >Goodbooks-10k</a
            >，按
            <a
              href="https://creativecommons.org/licenses/by-sa/4.0/"
              target="_blank"
              rel="noopener noreferrer"
              >CC BY-SA 4.0</a
            >
            许可使用。知阅整理了题材，补充了部分中文书名。星级为原站历史平均分，好评榜按样本中四星及五星的数量排列。
          </p>
          <p>
            书目简介和页数参考
            <a
              href="https://github.com/malcolmosh/goodbooks-10k-extended"
              target="_blank"
              rel="noopener noreferrer"
              >Goodbooks 扩展书库</a
            >。中文参考译名和译文仅辅助阅读，可能与正式出版物有差异。部分封面按版本从
            Goodreads、Amazon、Open Library 或 Google
            图书加载，无法显示时使用插画。
          </p>
        </section>
      </template>
      <Account
        v-else-if="Account && modal === 'settings'"
        :user="username"
        :count="profile.books.length"
        :has-guest="!!(profile.books.length || profile.genres.length)"
        :pending="authBusy"
        :failure="accountError"
        @submit="authenticate"
        @clear="accountError = ''"
        @panel="(n: string) => (modal = n)"
      />
      <template v-else-if="modal === 'settings'"
        ><h2 id="dialog-heading">书架设置</h2>
        <p>
          你已标记
          {{ profile.books.length }}
          本书。请用当前浏览器查看书架。更换浏览器或清除 Cookie
          后，可能无法找回这些记录。
        </p>
        <div class="actions settings-actions">
          <button @click="modal = 'about'">关于知阅</button>
          <button
            v-if="profile.books.length || profile.genres.length"
            class="remove"
            @click="modal = 'reset'"
          >
            清空书架和偏好
          </button>
        </div></template
      >
      <template v-else-if="modal === 'reset'"
        ><h2 id="dialog-heading">确认清空书架和偏好？</h2>
        <p>
          {{
            username
              ? "将清空账号「" +
                username +
                "」在所有浏览器中的书架、评分和偏好，账号仍会保留。"
              : "将永久删除当前游客书架中的图书记录、评分和偏好。"
          }}此操作无法撤销。
        </p>
        <div class="actions">
          <button @click="modal = ''">取消</button
          ><button class="primary" @click="boot(true)">确认清空</button>
        </div></template
      >
    </div>
  </dialog>
  <div class="toast" role="status" v-if="message && !modal">
    {{ message }}
    <button v-if="showUndo" :disabled="busy" @click="act('undo')">
      <Undo2 :size="15" />撤销
    </button>
  </div>
</template>
