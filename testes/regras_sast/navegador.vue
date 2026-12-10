<!-- Exemplos das regras de Vue (depsnitch/regras_sast/navegador.yml), lidos pelo `opengrep test`. Codigo ficticio, da "Loja". -->
<template>
  <section>
    <!-- ruleid: depsnitch.security.vue-html-sem-sanitizar -->
    <div v-html="produto.descricao"></div>
    <!-- ruleid: depsnitch.security.vue-html-sem-sanitizar -->
    <p :innerHTML="comentario"></p>
    <!-- ruleid: depsnitch.security.vue-html-sem-sanitizar -->
    <span v-html="`<b>${produto.nome}</b>`"></span>
    <!-- ok: depsnitch.security.vue-html-sem-sanitizar -->
    <div v-html="'<b>Loja</b>'"></div>
    <!-- ok: depsnitch.security.vue-html-sem-sanitizar -->
    <div v-html="DOMPurify.sanitize(produto.descricao)"></div>
    <!-- ok: depsnitch.security.vue-html-sem-sanitizar -->
    <p>{{ produto.descricao }}</p>
  </section>
</template>

<script setup lang="ts">
import DOMPurify from 'dompurify'
defineProps<{ produto: { nome: string, descricao: string }, comentario: string }>()
</script>
