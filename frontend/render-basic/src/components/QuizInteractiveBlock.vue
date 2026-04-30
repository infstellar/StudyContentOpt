<script setup lang="ts">
/**
 * 作用：
 *   渲染 period 阅读流中的 Quiz 练习卡，支持单选作答、提示和逐题反馈。
 *
 * 调用场景：
 *   `App.vue` 遍历 period interactive blocks 时调用。
 */

import { reactive } from "vue";

import type { ViewerQuizInteractiveBlock } from "../types";

const props = defineProps<{
  block: ViewerQuizInteractiveBlock;
}>();

const selectedOptions = reactive<Record<string, string>>({});
const expandedHints = reactive<Record<string, boolean>>({});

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
        v-for="(question, questionIndex) in props.block.structured_payload.questions"
        :key="question.question_id"
        class="quiz-question"
      >
        <div class="quiz-question-head">
          <span class="quiz-question-index">{{ questionIndex + 1 }}</span>
          <h4>{{ question.prompt }}</h4>
        </div>

        <div class="quiz-options">
          <label
            v-for="option in question.options"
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
