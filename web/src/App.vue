<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import ThreadSidebar from '@/components/ThreadSidebar.vue'
import { useChat } from '@/composables/useChat'
import CharacterSelectView from '@/views/CharacterSelectView.vue'
import ChatView from '@/views/ChatView.vue'

const chat = useChat()
const theme = ref<'dark' | 'light'>('dark')
const mobileSidebarOpen = ref(false)

function applyTheme(next: 'dark' | 'light') {
  theme.value = next
  document.documentElement.dataset.theme = next
  localStorage.setItem('roleplay-theme', next)
}

function toggleTheme() {
  applyTheme(theme.value === 'dark' ? 'light' : 'dark')
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && mobileSidebarOpen.value) {
    mobileSidebarOpen.value = false
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  const saved = localStorage.getItem('roleplay-theme')
  if (saved === 'light' || saved === 'dark') {
    applyTheme(saved)
  }
  void chat.init()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="flex h-full overflow-hidden bg-base text-fg-primary">
    <!-- Desktop sidebar -->
    <div class="hidden h-full lg:block">
      <ThreadSidebar
        :threads="chat.threads.value"
        :active-thread-id="chat.activeThread.value?.thread_id ?? null"
        :deleting-thread-id="chat.deletingThreadId.value"
        :health="chat.health.value"
        :theme="theme"
        :loading="chat.loadingInit.value"
        @select-thread="chat.selectThread"
        @delete-thread="chat.deleteThread"
        @show-characters="chat.showCharacters"
        @toggle-theme="toggleTheme"
      />
    </div>

    <!-- Mobile drawer backdrop -->
    <Transition
      enter-active-class="transition-opacity duration-200 ease-out"
      enter-from-class="opacity-0"
      enter-to-class="opacity-100"
      leave-active-class="transition-opacity duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-if="mobileSidebarOpen"
        class="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs lg:hidden"
        aria-hidden="true"
        @click="mobileSidebarOpen = false"
      />
    </Transition>

    <!-- Mobile slide-in drawer -->
    <Transition
      enter-active-class="transition-transform duration-250 ease-[cubic-bezier(0.16,1,0.3,1)]"
      enter-from-class="-translate-x-full"
      enter-to-class="translate-x-0"
      leave-active-class="transition-transform duration-180 ease-in"
      leave-from-class="translate-x-0"
      leave-to-class="-translate-x-full"
    >
      <div v-if="mobileSidebarOpen" class="fixed inset-y-0 left-0 z-50 lg:hidden">
        <ThreadSidebar
          :threads="chat.threads.value"
          :active-thread-id="chat.activeThread.value?.thread_id ?? null"
          :deleting-thread-id="chat.deletingThreadId.value"
          :health="chat.health.value"
          :theme="theme"
          :loading="chat.loadingInit.value"
          @select-thread="chat.selectThread"
          @delete-thread="chat.deleteThread"
          @show-characters="chat.showCharacters"
          @toggle-theme="toggleTheme"
          @close-mobile="mobileSidebarOpen = false"
        />
      </div>
    </Transition>

    <!-- Active view -->
    <ChatView
      v-if="chat.activeThread.value"
      :thread="chat.activeThread.value"
      :character="chat.activeCharacter.value"
      :messages="chat.messages.value"
      :loading="chat.loadingThread.value"
      :sending="chat.sending.value"
      :creating="chat.creatingThread.value"
      :error="chat.error.value"
      @send="chat.sendMessage"
      @new-thread="chat.startThread"
      @clear-error="chat.clearError"
      @open-sidebar="mobileSidebarOpen = true"
    />

    <CharacterSelectView
      v-else
      :characters="chat.characters.value"
      :character-details="chat.characterDetails"
      :threads="chat.threads.value"
      :loading="chat.loadingInit.value"
      :busy="chat.creatingThread.value || chat.loadingThread.value"
      :creating-character="chat.creatingCharacter.value"
      :deleting-character-slug="chat.deletingCharacterSlug.value"
      :error="chat.error.value"
      :on-create-character="chat.createCharacter"
      :on-delete-character="chat.deleteCharacter"
      @start="chat.startThread"
      @resume="chat.selectThread"
      @load-detail="chat.ensureCharacterDetail"
      @retry="chat.init"
      @open-sidebar="mobileSidebarOpen = true"
    />
  </div>
</template>
