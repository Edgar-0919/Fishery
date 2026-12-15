<template>
    <div id="app-root">
        <!-- 登录页不显示导航栏 -->
        <TopNavbar v-if="!isPublicPage" />
        <main :class="isPublicPage ? 'public-content' : 'page-content'">
            <router-view v-slot="{ Component }">
                <transition name="page" mode="out-in">
                    <component :is="Component" />
                </transition>
            </router-view>
        </main>
    </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import TopNavbar from '@/components/TopNavbar.vue'

const route = useRoute()
const isPublicPage = computed(() => Boolean(route.meta?.public))
</script>

<style scoped>
#app-root {
    width: 100%;
    min-height: 100vh;
}

.page-content {
    padding: 100px 0 56px;
    min-height: 100vh;
}

.public-content {
    min-height: 100vh;
}

@media (max-width: 768px) {
    .page-content {
        padding: 88px 0 40px;
    }
}
</style>
