<script setup lang="ts">
/**
 * 作用：
 *   渲染 period 阅读流中的 Quiz 练习卡，支持单选作答、提示和逐题反馈。
 *
 * 调用场景：
 *   `App.vue` 遍历 period interactive blocks 时调用。
 */

import { computed, reactive } from "vue";

import type {
  ViewerQuizInteractiveBlock,
  ViewerQuizOptionPayload,
  ViewerQuizQuestionPayload,
} from "../types";

const props = defineProps<{
  block: ViewerQuizInteractiveBlock;
}>();

const selectedOptions = reactive<Record<string, string>>({});
const expandedHints = reactive<Record<string, boolean>>({});
const questionsWithDisplayOptions = computed(() =>
  props.block.structured_payload.questions.map((question) => ({
    ...question,
    display_options: buildStableShuffledOptions(question),
  })),
);

/**
 * 作用：
 *   为单个 Quiz 小问生成稳定随机的展示选项顺序。
 *
 * 关键输入输出：
 *   输入小问结构与当前 block 的稳定身份字段，输出不改写原始 payload 的选项副本。
 *
 * 调用场景：
 *   模板渲染选项列表前调用，避免正确答案长期出现在固定位置。
 */
function buildStableShuffledOptions(
  question: ViewerQuizQuestionPayload,
): ViewerQuizOptionPayload[] {
  const seed = [
    props.block.period_id,
    props.block.block_id,
    question.question_id,
    ...question.options.map((option) => `${option.option_id}:${option.text}`),
  ].join("|");
  const options = [...question.options];

  for (let index = options.length - 1; index > 0; index -= 1) {
    const swapIndex = stableHash(`${seed}:${index}`) % (index + 1);
    [options[index], options[swapIndex]] = [options[swapIndex], options[index]];
  }

  return options;
}

/**
 * 作用：
 *   把稳定字符串映射为可复现的非负整数。
 *
 * 调用场景：
 *   确定性 shuffle 需要伪随机数时使用，避免重渲染时选项跳动。
 */
function stableHash(value: string): number {
  let hash = 2166136261;

  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }

  return hash >>> 0;
}

/**
 * 作用：
 *   切换单个小问的提示展示状态。
 *
 * 调用场景：
 *   用户点击“查看提示”或“收起提示”按钮时调用。
 */
function toggleHint(questionId: string): void {
  expandedHints[questionId] = !expandedHints[questionId];
}

/**
 * 作用：
 *   判断单个小问当前是否已经答对。
 *
 * 调用场景：
 *   模板根据该结果展示反馈文案和样式。
 */
function isCorrect(questionId: string, correctOptionId: string): boolean {
  return selectedOptions[questionId] === correctOptionId;
}
</script>

<template>
  <section class="quiz-card">
    <header class="quiz-card-header">
      <span class="quiz-card-kicker">练习 {{ props.block.cite_id }}</span>
      <h3>{{ props.block.title }}</h3>
      <p v-if="props.block.structured_payload.purpose">
        {{ props.block.structured_payload.purpose }}
      </p>
    </header>

    <div class="quiz-question-list">
      <article
        v-for="(question, questionIndex) in questionsWithDisplayOptions"
        :key="question.question_id"
        class="quiz-question"
      >
        <div class="quiz-question-head">
          <span class="quiz-question-index">{{ questionIndex + 1 }}</span>
          <h4>{{ question.prompt }}</h4>
        </div>

        <div class="quiz-options">
          <label
            v-for="option in question.display_options"
            :key="option.option_id"
            class="quiz-option"
            :class="{
              selected: selectedOptions[question.question_id] === option.option_id,
            }"
          >
            <input
              v-model="selectedOptions[question.question_id]"
              type="radio"
              :name="question.question_id"
              :value="option.option_id"
            />
            <span class="quiz-option-id">{{ option.option_id }}</span>
            <span>{{ option.text }}</span>
          </label>
        </div>

        <button
          v-if="question.hint"
          type="button"
          class="quiz-hint-toggle"
          @click="toggleHint(question.question_id)"
        >
          {{ expandedHints[question.question_id] ? "收起提示" : "查看提示" }}
        </button>
        <p v-if="question.hint && expandedHints[question.question_id]" class="quiz-hint">
          {{ question.hint }}
        </p>

        <div
          v-if="selectedOptions[question.question_id]"
          class="quiz-feedback"
          :class="{
            correct: isCorrect(question.question_id, question.correct_option_id),
          }"
        >
          <strong>
            {{
              isCorrect(question.question_id, question.correct_option_id)
                ? "答对了"
                : "未答对"
            }}
          </strong>
          <p>{{ question.explanation }}</p>
        </div>
      </article>
    </div>
  </section>
</template>
