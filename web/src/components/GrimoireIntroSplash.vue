<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { ARCANA_SYMBOLS } from '@/api/arcana'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import GrimoireEmblem from '@/components/GrimoireEmblem.vue'

const props = defineProps<{
  visible: boolean
}>()

const emit = defineEmits<{
  dismiss: []
}>()

// Position the 12 Major Arcana evenly every 30° precisely between the outer (48.5%) and inner (31.5%) rings
const orbitItems = ARCANA_SYMBOLS.map((symbol, idx) => {
  const deg = idx * 30 - 90
  const rad = (deg * Math.PI) / 180
  const radiusPct = 40.0
  return {
    symbol,
    left: `${(50 + radiusPct * Math.cos(rad)).toFixed(3)}%`,
    top: `${(50 + radiusPct * Math.sin(rad)).toFixed(3)}%`,
    rotate: `${idx * 30}deg`,
  }
})

// Deterministic ambient starlight motes floating around the periphery
const ambientMotes = [
  { left: '8%', top: '18%', size: 10, star: true, delay: '0s', dur: '2.3s' },
  { left: '15%', top: '72%', size: 5, star: false, delay: '0.35s', dur: '2.6s' },
  { left: '11%', top: '44%', size: 4, star: false, delay: '0.7s', dur: '2.1s' },
  { left: '22%', top: '26%', size: 4, star: false, delay: '0.2s', dur: '2.5s' },
  { left: '19%', top: '84%', size: 9, star: true, delay: '0.5s', dur: '2.4s' },
  { left: '6%', top: '60%', size: 8, star: true, delay: '0.9s', dur: '2.7s' },
  { left: '28%', top: '12%', size: 4, star: false, delay: '0.15s', dur: '2.2s' },
  { left: '30%', top: '88%', size: 5, star: false, delay: '0.6s', dur: '2.5s' },
  { left: '72%', top: '14%', size: 9, star: true, delay: '0.25s', dur: '2.4s' },
  { left: '78%', top: '28%', size: 4, star: false, delay: '0.8s', dur: '2.2s' },
  { left: '86%', top: '19%', size: 5, star: false, delay: '0.4s', dur: '2.6s' },
  { left: '92%', top: '38%', size: 10, star: true, delay: '0.1s', dur: '2.3s' },
  { left: '84%', top: '62%', size: 4, star: false, delay: '0.55s', dur: '2.5s' },
  { left: '90%', top: '78%', size: 9, star: true, delay: '0.3s', dur: '2.7s' },
  { left: '76%', top: '85%', size: 5, star: false, delay: '0.75s', dur: '2.2s' },
  { left: '68%', top: '90%', size: 8, star: true, delay: '0.45s', dur: '2.4s' },
  { left: '42%', top: '7%', size: 4, star: false, delay: '0.65s', dur: '2.3s' },
  { left: '58%', top: '93%', size: 4, star: false, delay: '0.2s', dur: '2.6s' },
]

function onKeydown(event: KeyboardEvent) {
  if (!props.visible) return
  if (event.key === 'Escape' || event.key === 'Enter' || event.key === ' ') {
    emit('dismiss')
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Transition name="grimoire-intro">
    <div
      v-if="visible"
      role="status"
      aria-label="Awakening the Grimoire"
      class="fixed inset-0 z-50 flex items-center justify-center overflow-hidden bg-base/96 p-4 backdrop-blur-md"
      @click="emit('dismiss')"
    >
      <!-- Outer viewport filigree corner brackets -->
      <span class="pointer-events-none absolute left-5 top-5 h-7 w-7 border-l-2 border-t-2 border-accent/45" aria-hidden="true" />
      <span class="pointer-events-none absolute right-5 top-5 h-7 w-7 border-r-2 border-t-2 border-accent/45" aria-hidden="true" />
      <span class="pointer-events-none absolute bottom-5 left-5 h-7 w-7 border-b-2 border-l-2 border-accent/45" aria-hidden="true" />
      <span class="pointer-events-none absolute bottom-5 right-5 h-7 w-7 border-b-2 border-r-2 border-accent/45" aria-hidden="true" />

      <!-- Faint cosmic meridian cross-lines radiating outward -->
      <svg
        class="pointer-events-none absolute inset-0 h-full w-full text-accent/[0.08]"
        preserveAspectRatio="none"
        viewBox="0 0 100 100"
        fill="none"
        stroke="currentColor"
        stroke-width="0.14"
        aria-hidden="true"
      >
        <line x1="0" y1="50" x2="100" y2="50" stroke-dasharray="1.2 1.2" />
        <line x1="50" y1="0" x2="50" y2="100" stroke-dasharray="1.2 1.2" />
        <line x1="0" y1="0" x2="100" y2="100" stroke-dasharray="0.8 1.6" />
        <line x1="100" y1="0" x2="0" y2="100" stroke-dasharray="0.8 1.6" />
      </svg>

      <!-- Floating ambient starlight motes & sparkles around the periphery -->
      <div class="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
        <span
          v-for="(mote, i) in ambientMotes"
          :key="i"
          class="grimoire-intro-mote absolute text-accent"
          :style="{
            left: mote.left,
            top: mote.top,
            '--mote-delay': mote.delay,
            '--mote-dur': mote.dur,
          }"
        >
          <span
            v-if="mote.star"
            class="block leading-none"
            :style="{ fontSize: `${mote.size}px`, textShadow: '0 0 10px var(--c-accent)' }"
          >
            ✦
          </span>
          <span
            v-else
            class="block rounded-full bg-accent"
            :style="{
              width: `${mote.size}px`,
              height: `${mote.size}px`,
              boxShadow: '0 0 10px var(--c-accent)',
            }"
          />
        </span>
      </div>

      <!-- Staggered concentric expanding arcane pulse ripples -->
      <div
        class="grimoire-intro-wave pointer-events-none absolute h-[min(78vmin,640px)] w-[min(78vmin,640px)] rounded-full"
        aria-hidden="true"
      />
      <div
        class="grimoire-intro-wave pointer-events-none absolute h-[min(78vmin,640px)] w-[min(78vmin,640px)] rounded-full"
        style="animation-delay: 1.1s"
        aria-hidden="true"
      />

      <!-- Soft central golden-indigo arcane glow -->
      <div
        class="pointer-events-none absolute h-[min(100vmin,960px)] w-[min(100vmin,960px)] rounded-full opacity-60"
        style="background: radial-gradient(circle, color-mix(in srgb, var(--c-accent) 28%, transparent) 0%, color-mix(in srgb, var(--c-accent) 8%, transparent) 48%, transparent 72%)"
        aria-hidden="true"
      />

      <!-- Grand Ritual Circle Stage -->
      <div
        class="grimoire-intro-circle relative flex items-center justify-center"
        style="width: min(94vmin, 780px); height: min(94vmin, 780px)"
      >
        <!-- Outer & inner carved magic-circle rings -->
        <svg
          class="pointer-events-none absolute inset-0 h-full w-full text-accent/55"
          viewBox="0 0 400 400"
          fill="none"
          stroke="currentColor"
          aria-hidden="true"
        >
          <circle cx="200" cy="200" r="196" stroke-width="1.4" />
          <circle cx="200" cy="200" r="189" stroke-width="0.9" stroke-dasharray="6 5" />
          <circle cx="200" cy="200" r="127" stroke-width="1" stroke-dasharray="3 6" opacity="0.65" />
          <circle cx="200" cy="200" r="120" stroke-width="0.85" opacity="0.5" />
        </svg>

        <!-- 12 Major Arcana orbiting counter-clockwise near the outer rim -->
        <div class="grimoire-orbit-ccw pointer-events-none absolute inset-0">
          <div
            v-for="item in orbitItems"
            :key="item.symbol"
            class="absolute flex h-16 w-16 items-center justify-center rounded-full border border-accent/55 bg-surface/90 p-1.5 text-accent shadow-lg sm:h-21 sm:w-21"
            :style="{
              left: item.left,
              top: item.top,
              transform: `translate(-50%, -50%) rotate(${item.rotate})`,
              boxShadow: '0 0 20px -4px color-mix(in srgb, var(--c-accent) 60%, transparent)',
            }"
          >
            <ArcanaSigil :symbol="item.symbol" :size="68" />
          </div>
        </div>

        <!-- Sovereign Grimoire Master Seal in the dead center -->
        <div
          class="relative z-10 flex h-56 w-56 items-center justify-center rounded-full border-[1.5px] border-accent/70 bg-base-deep/92 p-4 text-accent sm:h-76 sm:w-76"
          style="box-shadow: 0 0 60px -8px color-mix(in srgb, var(--c-accent) 70%, transparent), inset 0 0 32px color-mix(in srgb, var(--c-accent) 20%, transparent)"
        >
          <GrimoireEmblem :size="268" spin-ring />
        </div>
      </div>
    </div>
  </Transition>
</template>
