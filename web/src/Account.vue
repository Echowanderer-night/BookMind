<script setup lang="ts">
import { ref, computed, watch } from "vue";
import {
  Eye,
  EyeOff,
  UserRound,
  BookCheck,
  ChevronRight,
  LogOut,
} from "lucide-vue-next";
const props = defineProps<{
  user: string;
  count: number;
  hasGuest: boolean;
  pending: boolean;
  failure: string;
}>();
const emit = defineEmits<{
  submit: [mode: string, data: object];
  panel: [name: string];
  clear: [];
}>();
const register = ref(false),
  name = ref(""),
  password = ref(""),
  repeated = ref(""),
  reveal = ref(false),
  merge = ref(false),
  validation = ref("");
const reminder = computed(() => validation.value || props.failure);
watch(register, () => {
  password.value = repeated.value = validation.value = "";
  reveal.value = false;
  merge.value = register.value;
  emit("clear");
});
function submit() {
  if (props.pending) return;
  validation.value = "";
  if (!name.value.trim() || password.value.trim().length === 0) {
    validation.value = "请输入用户名和密码。";
    return;
  }
  if (register.value && password.value !== repeated.value) {
    validation.value = "两次输入的密码不一致。";
    return;
  }
  emit("submit", register.value ? "register" : "login", {
    username: name.value.trim(),
    password: password.value,
    merge_guest: props.hasGuest && merge.value,
  });
}
</script>
<template>
  <section class="account">
    <div class="profile-icon"><UserRound :size="24" /></div>
    <template v-if="user">
      <h2 id="dialog-heading">{{ user }}</h2>
      <p class="sync-summary">
        <BookCheck :size="17" />账号书架 · 已标记 {{ count }} 本
      </p>
      <p class="intro">
        在其他浏览器登录同一账号，就能继续查看你的评分、书架和阅读偏好。
      </p>
      <button
        class="primary submit"
        :disabled="pending"
        @click="emit('submit', 'logout', {})"
      >
        <LogOut :size="17" />退出登录
      </button>
    </template>
    <template v-else>
      <h2 id="dialog-heading">{{ register ? "创建知阅账号" : "登录知阅" }}</h2>
      <p class="intro">登录后，在不同浏览器之间同步书架和阅读偏好。</p>
      <form
        @submit.prevent="submit"
        @input="
          validation = '';
          emit('clear');
        "
      >
        <label
          >用户名<input
            v-model="name"
            autocomplete="username"
            required
            minlength="2"
            maxlength="24"
            :placeholder="
              register ? '2 至 24 个汉字、字母、数字、_ 或 -' : '请输入用户名'
            "
        /></label>
        <div class="pw-wrap">
          <label
            >密码<input
              v-model="password"
              :type="reveal ? 'text' : 'password'"
              required
              :autocomplete="register ? 'new-password' : 'current-password'"
              minlength="8"
              maxlength="128"
              :placeholder="register ? '至少 8 个字符' : '请输入密码'"
          /></label>
          <button
            type="button"
            :aria-label="reveal ? '隐藏密码' : '显示密码'"
            @click="reveal = !reveal"
          >
            <EyeOff v-if="reveal" :size="18" /><Eye v-else :size="18" />
          </button>
        </div>
        <label v-if="register"
          >确认密码<input
            v-model="repeated"
            :type="reveal ? 'text' : 'password'"
            required
            autocomplete="new-password"
            minlength="8"
            maxlength="128"
            placeholder="再次输入密码"
        /></label>
        <div v-if="hasGuest" class="merge-choice">
          <label
            ><input
              type="checkbox"
              v-model="merge"
            />将游客书架和偏好合并到账号</label
          >
          <p>
            {{
              merge
                ? "合并后会清空游客记录。相同图书的已有记录以账号为准。"
                : "游客记录留在这个浏览器，退出账号后可以继续查看。"
            }}
          </p>
        </div>
        <p v-if="reminder" role="alert">{{ reminder }}</p>
        <button type="submit" class="primary submit" :disabled="pending">
          {{ pending ? "请稍候…" : register ? "注册并登录" : "登录" }}
        </button>
        <button
          type="button"
          class="switch"
          :disabled="pending"
          @click="register = !register"
        >
          {{ register ? "已有账号？去登录" : "没有账号？免费注册" }}
        </button>
      </form>
    </template>
    <p v-if="user && reminder" role="alert">{{ reminder }}</p>
    <div class="account-links">
      <button @click="emit('panel', 'about')">
        关于知阅<ChevronRight :size="16" />
      </button>
      <button v-if="hasGuest" class="remove" @click="emit('panel', 'reset')">
        清空书架和偏好
      </button>
    </div>
  </section>
</template>
<style scoped>
.account h2 {
  margin: 12px 0 5px;
  overflow-wrap: anywhere;
}
.profile-icon {
  display: grid;
  place-items: center;
  background: #e7f2e9;
  color: var(--green);
  width: 46px;
  height: 46px;
  border-radius: 50%;
}
.intro,
.merge-choice p {
  font-size: 14px;
  color: var(--muted);
  line-height: 1.75;
}
.intro {
  margin: 6px 0 18px;
}
.sync-summary {
  color: var(--green);
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
  font-size: 14px;
}
label {
  display: block;
  color: #26483c;
  font-weight: 600;
  font-size: 14px;
  margin-top: 14px;
}
input:not([type="checkbox"]) {
  display: block;
  margin-top: 6px;
  border: 1px solid #cddbd3;
  background: #fafcf9;
  height: 45px;
  border-radius: 10px;
  font-size: 16px;
  padding: 0 12px;
  font-weight: 400;
}
input::placeholder {
  font-size: 14px;
}
.pw-wrap {
  position: relative;
}
.pw-wrap button {
  position: absolute;
  right: 0;
  bottom: 0;
  height: 45px;
  width: 45px;
  color: var(--muted);
}
.pw-wrap input:not([type="checkbox"]) {
  padding-right: 46px;
}
.merge-choice {
  padding: 12px;
  background: #f3f7f2;
  border-radius: 12px;
  margin-top: 14px;
}
.merge-choice label {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
}
.merge-choice p {
  font-size: 13px;
  margin: 4px 0 0 25px;
}
input[type="checkbox"] {
  width: 17px;
  height: 17px;
  accent-color: var(--green);
  margin: 0;
  flex: none;
}
.submit,
.switch {
  width: 100%;
  min-height: 44px;
}
.submit {
  margin-top: 16px;
}
.switch {
  color: var(--green);
  font-size: 14px;
  margin: 5px 0;
}
.account-links {
  border-top: 1px solid var(--line);
  margin-top: 14px;
  padding-top: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  color: var(--muted);
}
.account-links button {
  min-height: 40px;
}
.account-links .remove,
[role="alert"] {
  color: #9a3928;
}
[role="alert"] {
  font-size: 14px;
  margin-top: 12px;
}
</style>
