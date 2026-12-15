<script setup lang="ts">
defineProps<{ columns: string[]; rows: string[][] }>()
</script>

<template>
  <div class="table-scroll" tabindex="0">
    <table class="data-table">
      <thead><tr><th v-for="name in columns" :key="name" :title="name">{{ name }}</th></tr></thead>
      <tbody><tr v-for="(row, i) in rows" :key="i">
        <td v-for="(cell, j) in row" :key="j" :title="cell">
          <span v-if="cell.trim()">{{ cell }}</span><span v-else class="missing" aria-label="缺失">—</span>
        </td>
      </tr></tbody>
    </table>
  </div>
</template>
