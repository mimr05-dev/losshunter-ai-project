<script setup lang="ts">
interface Turn {
  role: 'user' | 'assistant'
  content: string
  status?: string
  citations?: { id: string, record: Record<string, unknown> | null }[]
}

const turns = ref<Turn[]>([])
const message = ref('')
const busy = ref(false)
const examples = [
  'Why was Line 2 slow on 17 November 2026?',
  'How many times did M2-03 stop on H-21 in November 2026?',
  'Why is the November 2026 bill different from October?',
  'Which machine lost the most money in November 2026?',
]

async function ask(text?: string) {
  // Sends the question with the last few turns; the backend checks every number before answering
  const question = (text ?? message.value).trim()
  if (!question || busy.value) return
  const history = turns.value.slice(-6).map(t => ({ role: t.role, content: t.content }))
  turns.value.push({ role: 'user', content: question })
  message.value = ''
  busy.value = true
  try {
    const result = await $fetch<{ reply: string, status: string, citations: Turn['citations'] }>('/api/chat', { method: 'POST', body: { message: question, history } })
    turns.value.push({ role: 'assistant', content: result.reply, status: result.status, citations: result.citations })
  }
  catch (err) {
    turns.value.push({ role: 'assistant', content: errorMessage(err), status: 'error' })
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="mx-auto flex max-w-3xl flex-col gap-4">
    <div>
      <h1 class="text-2xl font-semibold tracking-tight">Ask LossHunter</h1>
      <p class="text-sm text-ink-soft">Answers come only from your factory's data, with the records they used. If an answer can't be checked, it says so instead of guessing.</p>
    </div>
    <div v-if="!turns.length" class="flex flex-wrap gap-2">
      <button v-for="example in examples" :key="example" class="btn-secondary text-left" @click="ask(example)">{{ example }}</button>
    </div>
    <div class="space-y-3">
      <div v-for="(turn, index) in turns" :key="index" :class="turn.role === 'user' ? 'ml-auto max-w-[85%]' : 'max-w-[95%]'">
        <div class="rounded-xl px-4 py-3 text-sm" :class="turn.role === 'user' ? 'bg-accent text-on-accent' : 'card'">
          <p class="whitespace-pre-wrap">{{ turn.content }}</p>
          <details v-if="turn.citations?.length" class="mt-2 text-xs text-ink-soft">
            <summary class="cursor-pointer">{{ turn.citations.length }} source record{{ turn.citations.length > 1 ? 's' : '' }}</summary>
            <ul class="mt-1 space-y-1">
              <li v-for="citation in turn.citations" :key="citation.id">
                <NuxtLink v-if="citation.id.startsWith('loss:')" :to="`/losses/${citation.id.split(':')[1]}`" class="font-mono underline">{{ citation.id }}</NuxtLink>
                <span v-else class="font-mono">{{ citation.id }}</span>
              </li>
            </ul>
          </details>
          <p v-if="turn.status && turn.status.startsWith('refused')" class="mt-2 text-xs text-warning">Safe refusal ({{ turn.status.replace('refused_', '') }})</p>
        </div>
      </div>
      <p v-if="busy" class="text-sm text-ink-soft">Checking the data...</p>
    </div>
    <form class="sticky bottom-4 flex gap-2" @submit.prevent="ask()">
      <input v-model="message" class="input" maxlength="1000" placeholder="Ask about losses, OEE or energy" :disabled="busy">
      <button class="btn-primary" :disabled="busy || !message.trim()">Ask</button>
    </form>
  </div>
</template>
