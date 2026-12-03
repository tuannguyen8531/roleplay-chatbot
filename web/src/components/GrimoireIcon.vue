<script setup lang="ts">
export type GrimoireIconName =
  | 'begin'
  | 'continue'
  | 'delete'
  | 'send'
  | 'chronicles'
  | 'lore'
  | 'summon'
  | 'back'
  | 'sun'
  | 'moon'

withDefaults(
  defineProps<{
    name: GrimoireIconName
    size?: number
  }>(),
  {
    size: 16,
  },
)
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-linecap="square"
    stroke-linejoin="miter"
    aria-hidden="true"
  >
    <!-- Begin New Tale: Carved Gothic Portal & Radiant Star-Key Relic -->
    <template v-if="name === 'begin'">
      <!-- Heavy carved Gothic pointed archway -->
      <path
        d="M3.5 21H20.5V19.2H18.8V10.5C18.8 6.4 15.8 3.2 12 2.2C8.2 3.2 5.2 6.4 5.2 10.5V19.2H3.5V21Z"
        stroke-width="1.5"
        fill="currentColor"
        fill-opacity="0.16"
      />
      <!-- Inner pointed doorway arch -->
      <path d="M7.6 19.2V11C7.6 8.2 9.5 5.9 12 5C14.5 5.9 16.4 8.2 16.4 11V19.2" stroke-width="1.35" />
      <!-- Radiant 4-point astral star revealed inside the portal -->
      <g class="grimoire-door-glow">
        <path
          d="M14.6 9.2L15.4 11.4L17.6 12.2L15.4 13L14.6 15.2L13.8 13L11.6 12.2L13.8 11.4Z"
          fill="currentColor"
          stroke="none"
        />
      </g>
      <!-- Carved swinging temple door leaf with solid dark-fantasy silhouette -->
      <g class="grimoire-door-leaf">
        <path
          d="M7.6 19.2V11C7.6 8.2 9.5 5.9 12 5C14.5 5.9 16.4 8.2 16.4 11V19.2H7.6Z"
          fill="currentColor"
          fill-opacity="0.34"
          stroke-width="1.3"
        />
        <path d="M12 5.4V19M8 15.5H16" stroke-width="0.95" />
        <polygon points="14.2,11.6 15.3,12.7 14.2,13.8 13.1,12.7" fill="currentColor" stroke="none" />
      </g>
      <!-- Keystone diamond at apex -->
      <polygon points="12,1.2 13.2,2.4 12,3.6 10.8,2.4" fill="currentColor" stroke="none" />
    </template>

    <!-- Continue Tale: Carved Open Grimoire Relic & Tapered Spear-Arrow -->
    <template v-else-if="name === 'continue'">
      <!-- Solid carved left tome cover/page -->
      <path
        d="M2.5 5.4C5.1 4.2 8.2 4.3 10.6 6.4V19.4C8.2 17.5 5.1 17.4 2.5 18.6V5.4Z"
        fill="currentColor"
        fill-opacity="0.24"
        stroke-width="1.5"
      />
      <path d="M4.8 9H8.2M4.8 12H8.2M4.8 15H7.2" stroke-width="1.05" />
      <!-- Turning right page -->
      <g class="grimoire-continue-page">
        <path
          d="M10.6 6.4C13 4.3 16.1 4.2 18.7 5.4V18.6C16.1 17.4 13 17.5 10.6 19.4V6.4Z"
          fill="currentColor"
          fill-opacity="0.12"
          stroke-width="1.45"
        />
      </g>
      <!-- Sharp carved fantasy spear-arrow -->
      <g class="grimoire-continue-arrow">
        <path d="M12.2 12.2H18.4" stroke-width="1.65" />
        <polygon points="21.8,12.2 16.4,8.6 17.7,12.2 16.4,15.8" fill="currentColor" stroke="none" />
        <polygon points="11.4,12.2 12.6,11 13.8,12.2 12.6,13.4" fill="currentColor" stroke="none" />
      </g>
    </template>

    <!-- Delete / Farewell: Shattered Obsidian Seal (carved solid shards) -->
    <template v-else-if="name === 'delete'">
      <g class="grimoire-part-left">
        <path
          d="M10.5 2.4L2.6 12L10.5 21.6L9.1 15.2L10.9 12L9.1 8.8L10.5 2.4Z"
          fill="currentColor"
          fill-opacity="0.26"
          stroke-width="1.5"
        />
        <polygon points="6.2,12 7.4,10.7 8.4,12 7.4,13.3" fill="currentColor" stroke="none" />
      </g>
      <g class="grimoire-part-right">
        <path
          d="M13.5 2.4L21.4 12L13.5 21.6L14.9 15.2L13.1 12L14.9 8.8L13.5 2.4Z"
          fill="currentColor"
          fill-opacity="0.26"
          stroke-width="1.5"
        />
        <polygon points="17.8,12 16.6,10.7 15.6,12 16.6,13.3" fill="currentColor" stroke="none" />
      </g>
    </template>

    <!-- Send Reply: Tapered Fantasy Feather Quill & 4-Point Ink Spark -->
    <template v-else-if="name === 'send'">
      <g class="grimoire-send-quill">
        <path
          d="M21 3C14.2 3.2 8.4 7.8 6.8 15.8L4.2 20.6L9 18C16.8 16.4 20.8 10.6 21 3Z"
          fill="currentColor"
          fill-opacity="0.24"
          stroke-width="1.5"
        />
        <path d="M4.2 20.6L16.2 8.6" stroke-width="1.55" />
        <path d="M11.8 9.2L13.2 11.8M15 6.8L16.2 9.2M9.2 12.6L10.8 14.8" stroke-width="1.05" />
      </g>
      <g class="grimoire-send-spark">
        <path
          d="M18.2 14.4L19.1 17.1L21.8 18L19.1 18.9L18.2 21.6L17.3 18.9L14.6 18L17.3 17.1Z"
          fill="currentColor"
          stroke="none"
        />
      </g>
    </template>

    <!-- Chronicles Drawer: Clasped Grimoire Tome with Solid Carved Star Emblem -->
    <template v-else-if="name === 'chronicles'">
      <path
        d="M5 2.6H19.4V21.4H5L3.6 19.8V4.2L5 2.6Z"
        fill="currentColor"
        fill-opacity="0.2"
        stroke-width="1.55"
      />
      <!-- Spine + metal clasp bands -->
      <path d="M7.6 2.6V21.4M3.8 7H7.6M3.8 12H7.6M3.8 17H7.6" stroke-width="1.35" />
      <!-- Solid 4-point astral cover crest -->
      <path
        d="M13.6 7.4L14.9 10.7L18.2 12L14.9 13.3L13.6 16.6L12.3 13.3L9 12L12.3 10.7Z"
        fill="currentColor"
        stroke="none"
      />
      <polygon points="16.8,5.2 17.6,6 16.8,6.8 16,6" fill="currentColor" stroke="none" />
      <polygon points="16.8,17.2 17.6,18 16.8,18.8 16,18" fill="currentColor" stroke="none" />
    </template>

    <!-- Companion Lore: Radiant Carved Open Tome with Astral Crown -->
    <template v-else-if="name === 'lore'">
      <path
        d="M2.4 7.2C5.2 5.8 9 5.9 12 8.4C15 5.9 18.8 5.8 21.6 7.2V19C18.8 17.6 15 17.7 12 20.2C9 17.7 5.2 17.6 2.4 19V7.2Z"
        fill="currentColor"
        fill-opacity="0.2"
        stroke-width="1.5"
      />
      <path d="M12 8.4V20.2" stroke-width="1.5" />
      <path d="M5.2 10.6H9.2M5.2 13.8H8.6M14.8 10.6H18.8M15.4 13.8H18.8" stroke-width="1.05" />
      <!-- Radiant diamond star above tome -->
      <path
        d="M12 1.6L13 4.1L15.5 5.1L13 6.1L12 8.6L11 6.1L8.5 5.1L11 4.1Z"
        fill="currentColor"
        stroke="none"
      />
    </template>

    <!-- Summon Companion: Large Heroic Astral Star inside Segmented Ritual Circle (continuous spin on hover) -->
    <template v-else-if="name === 'summon'">
      <g class="grimoire-summon-ring">
        <circle cx="12" cy="12" r="10.2" stroke-width="1.45" stroke-dasharray="5.2 2.8" />
        <circle cx="12" cy="12" r="8.2" stroke-width="0.95" stroke-dasharray="2.2 2.8" />
        <!-- Cardinal rune diamonds -->
        <polygon points="12,0.8 13,1.8 12,2.8 11,1.8" fill="currentColor" stroke="none" />
        <polygon points="23.2,12 22.2,13 21.2,12 22.2,11" fill="currentColor" stroke="none" />
        <polygon points="12,23.2 11,22.2 12,21.2 13,22.2" fill="currentColor" stroke="none" />
        <polygon points="0.8,12 1.8,11 2.8,12 1.8,13" fill="currentColor" stroke="none" />
      </g>
      <!-- Large, bold, sharp-faceted 8-point fantasy starburst -->
      <g class="grimoire-summon-star">
        <path
          d="M12 2.4L14.2 9.8L21.6 12L14.2 14.2L12 21.6L9.8 14.2L2.4 12L9.8 9.8Z"
          fill="currentColor"
          stroke="none"
        />
        <path
          d="M6.4 6.4L10.7 9.6L12 8.4L13.3 9.6L17.6 6.4L14.4 10.7L15.6 12L14.4 13.3L17.6 17.6L13.3 14.4L12 15.6L10.7 14.4L6.4 17.6L9.6 13.3L8.4 12L9.6 10.7Z"
          fill="currentColor"
          fill-opacity="0.55"
          stroke="none"
        />
      </g>
    </template>

    <!-- Sun (Theme Toggle): Sharp Carved Alchemical Sol Invictus -->
    <template v-else-if="name === 'sun'">
      <circle cx="12" cy="12" r="4.4" fill="currentColor" fill-opacity="0.28" stroke-width="1.6" />
      <circle cx="12" cy="12" r="1.8" fill="currentColor" stroke="none" />
      <!-- 8 tapered spear-rays -->
      <polygon points="12,1.6 13.3,6.2 10.7,6.2" fill="currentColor" stroke="none" />
      <polygon points="12,22.4 13.3,17.8 10.7,17.8" fill="currentColor" stroke="none" />
      <polygon points="1.6,12 6.2,10.7 6.2,13.3" fill="currentColor" stroke="none" />
      <polygon points="22.4,12 17.8,10.7 17.8,13.3" fill="currentColor" stroke="none" />
      <polygon points="4.6,4.6 8.3,7.1 7.1,8.3" fill="currentColor" stroke="none" />
      <polygon points="19.4,19.4 15.7,16.9 16.9,15.7" fill="currentColor" stroke="none" />
      <polygon points="19.4,4.6 16.9,8.3 15.7,7.1" fill="currentColor" stroke="none" />
      <polygon points="4.6,19.4 7.1,15.7 8.3,16.9" fill="currentColor" stroke="none" />
    </template>

    <!-- Moon (Theme Toggle): Carved Crescent Relic cradling Astral Star -->
    <template v-else-if="name === 'moon'">
      <path
        d="M18.4 15.6A7.8 7.8 0 0 1 8.4 5.6A7.8 7.8 0 1 0 18.4 15.6Z"
        fill="currentColor"
        fill-opacity="0.3"
        stroke-width="1.6"
      />
      <path
        d="M16.6 4.4L17.5 7.1L20.2 8L17.5 8.9L16.6 11.6L15.7 8.9L13 8L15.7 7.1Z"
        fill="currentColor"
        stroke="none"
      />
      <polygon points="19.6,12.2 20.5,13.1 19.6,14 18.7,13.1" fill="currentColor" stroke="none" />
    </template>

    <!-- Back: Tapered Fantasy Spear-Arrow with Carved Barbs -->
    <template v-else>
      <path d="M18.8 12H7.6" stroke-width="1.65" />
      <polygon points="3.2,12 9.8,7.4 8.2,12 9.8,16.6" fill="currentColor" stroke="none" />
      <path d="M13.6 10V14M16 10.6V13.4" stroke-width="1.2" />
      <polygon points="20.4,12 19,10.6 17.6,12 19,13.4" fill="currentColor" stroke="none" />
    </template>
  </svg>
</template>
