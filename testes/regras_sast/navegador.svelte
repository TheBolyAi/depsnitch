<!-- Exemplos das regras de Svelte (depsnitch/regras_sast/navegador.yml), lidos pelo `opengrep test`. Codigo ficticio, da "Loja". -->
<script lang="ts">
  import DOMPurify from 'dompurify'
  export let produto: { nome: string, descricao: string }
</script>

<section>
  <!-- ruleid: depsnitch.security.svelte-html-sem-sanitizar -->
  {@html produto.descricao}
  <!-- ruleid: depsnitch.security.svelte-html-sem-sanitizar -->
  {@html `<b>${produto.nome}</b>`}
  <!-- ok: depsnitch.security.svelte-html-sem-sanitizar -->
  {@html '<b>Loja</b>'}
  <!-- ok: depsnitch.security.svelte-html-sem-sanitizar -->
  {@html DOMPurify.sanitize(produto.descricao)}
  <!-- ok: depsnitch.security.svelte-html-sem-sanitizar -->
  <p>{produto.descricao}</p>
</section>
