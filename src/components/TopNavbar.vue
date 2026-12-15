<template>
    <nav class="top-navbar">
        <div class="navbar-inner">
            <!-- 移动端菜单 -->
            <button class="menu-toggle" type="button" aria-label="打开导航菜单" @click="drawerVisible = true">
                <el-icon size="20"><Menu /></el-icon>
            </button>

            <!-- 品牌 -->
            <router-link class="brand" to="/home" aria-label="返回首页">
                <span class="brand-mark">
                    <img src="../static/newfish_logo.png" alt="智慧渔业" />
                </span>
                <span class="brand-name">智慧渔业</span>
            </router-link>

            <!-- 主导航 -->
            <div class="nav-links">
                <router-link
                    v-for="item in navItems"
                    :key="item.key"
                    :to="item.route"
                    class="nav-link"
                    :class="{ active: activeNav === item.key }"
                >
                    {{ item.label }}
                </router-link>
            </div>

            <!-- 右侧状态与用户 -->
            <div class="nav-right">
                <div class="live-clock">
                    <span class="clock-label">当前时间</span>
                    <span class="clock-time">{{ clockText }}</span>
                </div>

                <el-dropdown trigger="click" @command="handleCommand">
                    <button class="user-trigger" type="button">
                        <span class="avatar">{{ avatarText }}</span>
                        <span class="user-name">{{ displayName }}</span>
                        <el-icon size="12"><ArrowDown /></el-icon>
                    </button>
                    <template #dropdown>
                        <el-dropdown-menu>
                            <el-dropdown-item command="password">修改密码</el-dropdown-item>
                            <el-dropdown-item command="logout">退出登录</el-dropdown-item>
                        </el-dropdown-menu>
                    </template>
                </el-dropdown>
            </div>
        </div>

        <!-- 移动端抽屉 -->
        <el-drawer
            v-model="drawerVisible"
            direction="ltr"
            size="300px"
            :with-header="false"
            class="nav-drawer"
            append-to-body
        >
            <div class="drawer-inner">
                <div class="drawer-brand">
                    <span class="brand-mark">
                        <img src="../static/newfish_logo.png" alt="智慧渔业" />
                    </span>
                    <span class="brand-name">智慧渔业</span>
                    <button class="drawer-close" type="button" aria-label="关闭菜单" @click="drawerVisible = false">
                        <el-icon size="16"><Close /></el-icon>
                    </button>
                </div>

                <nav class="drawer-links">
                    <router-link
                        v-for="item in navItems"
                        :key="item.key"
                        :to="item.route"
                        class="drawer-link"
                        :class="{ active: activeNav === item.key }"
                        @click="drawerVisible = false"
                    >
                        <span>{{ item.label }}</span>
                        <el-icon size="14"><ArrowRight /></el-icon>
                    </router-link>
                </nav>

                <div class="drawer-footer">
                    <div class="drawer-user">
                        <span class="avatar">{{ avatarText }}</span>
                        <span class="user-name">{{ displayName }}</span>
                    </div>
                    <el-button class="drawer-btn" @click="openPasswordDialog">修改密码</el-button>
                    <el-button class="drawer-btn is-danger" @click="handleLogout">退出登录</el-button>
                </div>
            </div>
        </el-drawer>

        <!-- 修改密码弹窗 -->
        <el-dialog v-model="passwordVisible" title="修改密码" width="420px" append-to-body>
            <el-form label-width="86px">
                <el-form-item label="原密码">
                    <el-input v-model="passwordForm.oldPassword" type="password" show-password />
                </el-form-item>
                <el-form-item label="新密码">
                    <el-input v-model="passwordForm.newPassword" type="password" show-password />
                </el-form-item>
                <el-form-item label="确认新密码">
                    <el-input v-model="passwordForm.confirmPassword" type="password" show-password />
                </el-form-item>
            </el-form>
            <template #footer>
                <el-button @click="passwordVisible = false">取消</el-button>
                <el-button type="primary" :loading="submitting" @click="submitPassword">确认修改</el-button>
            </template>
        </el-dialog>
    </nav>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowDown, ArrowRight, Close, Menu } from '@element-plus/icons-vue'
import {
    changePassword,
    fetchCurrentUser,
    getAuthUser,
    logout
} from '@/services/api'

const router = useRouter()
const route = useRoute()

const navItems = [
    { key: 'home', label: '实时监控', route: '/home' },
    { key: 'alerts', label: '告警中心', route: '/alerts' },
    { key: 'tasks', label: '工单管理', route: '/tasks' },
    { key: 'devices', label: '设备控制', route: '/devices' },
    { key: 'dataAnalysis', label: '数据分析', route: '/data-analysis' },
    { key: 'agentChat', label: 'AI 助手', route: '/agent-chat' }
]

const currentUser = ref(getAuthUser() || {})
const passwordVisible = ref(false)
const submitting = ref(false)
const drawerVisible = ref(false)
const passwordForm = reactive({
    oldPassword: '',
    newPassword: '',
    confirmPassword: ''
})

const activeNav = computed(() => {
    const matched = navItems.find(item => route.path === item.route)
    return matched ? matched.key : 'home'
})

const displayName = computed(() =>
    currentUser.value?.display_name || currentUser.value?.username || '用户'
)
const avatarText = computed(() => String(displayName.value).trim().slice(0, 1).toUpperCase() || 'U')

// 顶栏实时时钟（秒级）
const now = ref(new Date())
const clockText = computed(() => {
    const pad = n => String(n).padStart(2, '0')
    return `${pad(now.value.getHours())}:${pad(now.value.getMinutes())}:${pad(now.value.getSeconds())}`
})

let clockTimer = null

function handleLogout() {
    drawerVisible.value = false
    logout()
    router.replace('/login')
}

async function handleCommand(command) {
    if (command === 'logout') {
        handleLogout()
        return
    }
    if (command === 'password') {
        openPasswordDialog()
    }
}

function openPasswordDialog() {
    drawerVisible.value = false
    passwordForm.oldPassword = ''
    passwordForm.newPassword = ''
    passwordForm.confirmPassword = ''
    passwordVisible.value = true
}

async function submitPassword() {
    if (!passwordForm.oldPassword || !passwordForm.newPassword) {
        ElMessage.warning('请填写原密码与新密码')
        return
    }
    if (passwordForm.newPassword.length < 6) {
        ElMessage.warning('新密码至少 6 位')
        return
    }
    if (passwordForm.newPassword !== passwordForm.confirmPassword) {
        ElMessage.warning('两次输入的新密码不一致')
        return
    }

    submitting.value = true
    try {
        const result = await changePassword(passwordForm.oldPassword, passwordForm.newPassword)
        if (result.success) {
            ElMessage.success(result.message || '密码已更新，请重新登录')
            passwordVisible.value = false
            logout()
            router.replace('/login')
        } else {
            ElMessage.error(result.message || '密码修改失败')
        }
    } finally {
        submitting.value = false
    }
}

onMounted(async () => {
    clockTimer = setInterval(() => {
        now.value = new Date()
    }, 1000)

    // 刷新一次用户信息，顺便校验令牌是否仍然有效
    const result = await fetchCurrentUser()
    if (result.success && result.user) {
        currentUser.value = result.user
    }
})

onBeforeUnmount(() => {
    if (clockTimer) clearInterval(clockTimer)
    clockTimer = null
})
</script>

<style scoped>
.top-navbar {
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 76px;
    z-index: 1000;
    background: rgba(8, 31, 27, 0.94);
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    backdrop-filter: blur(18px) saturate(140%);
}

.navbar-inner {
    display: flex;
    align-items: center;
    gap: 24px;
    width: min(1760px, calc(100% - 48px));
    height: 100%;
    margin: 0 auto;
}

/* 品牌 */
.brand {
    display: flex;
    align-items: center;
    gap: 11px;
    flex-shrink: 0;
}
.brand-mark {
    display: grid;
    place-items: center;
    width: 78px;
    height: 52px;
    flex-shrink: 0;
}
.brand-mark img {
    width: 100%;
    height: 100%;
    object-fit: contain;
    filter: drop-shadow(0 6px 12px rgba(0, 0, 0, 0.32));
}
.brand-name {
    color: #f2f7f5;
    font-size: 16.5px;
    font-weight: 650;
    letter-spacing: 0.02em;
    line-height: 1.1;
}

/* 导航 */
.nav-links {
    display: flex;
    align-items: center;
    gap: 2px;
    flex: 1;
    min-width: 0;
}
.nav-link {
    position: relative;
    padding: 9px 13px;
    border-radius: 9px;
    color: rgba(224, 238, 233, 0.72);
    font-size: 13.5px;
    font-weight: 500;
    white-space: nowrap;
    transition: color 0.2s ease, background 0.2s ease;
}
.nav-link:hover {
    color: #ffffff;
    background: rgba(255, 255, 255, 0.07);
}
.nav-link.active {
    color: #ffffff;
    background: rgba(255, 255, 255, 0.1);
}
.nav-link.active::after {
    content: "";
    position: absolute;
    left: 13px;
    right: 13px;
    bottom: 4px;
    height: 2px;
    border-radius: 2px;
    background: linear-gradient(90deg, #3dd6c0, rgba(61, 214, 192, 0));
}

/* 右侧 */
.nav-right {
    display: flex;
    align-items: center;
    gap: 16px;
    margin-left: auto;
    flex-shrink: 0;
}
.live-clock {
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    line-height: 1.2;
    padding-right: 16px;
    border-right: 1px solid rgba(255, 255, 255, 0.1);
}
.clock-label {
    color: rgba(214, 232, 226, 0.62);
    font-size: 10.5px;
    letter-spacing: 0.08em;
}
.clock-time {
    color: #ffffff;
    font-family: var(--font-mono);
    font-size: 13.5px;
    letter-spacing: 0.06em;
    font-variant-numeric: tabular-nums;
}

.user-trigger {
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 5px 10px 5px 5px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.06);
    color: #ffffff;
    cursor: pointer;
    transition: background 0.2s ease, border-color 0.2s ease;
}
.user-trigger:hover {
    background: rgba(255, 255, 255, 0.12);
    border-color: rgba(255, 255, 255, 0.2);
}
.avatar {
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    border-radius: 50%;
    background: linear-gradient(135deg, #1fb6a3, #0a675d);
    color: #ffffff;
    font-size: 13px;
    font-weight: 700;
    flex-shrink: 0;
}
.user-name {
    max-width: 90px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: #ffffff;
    font-size: 12.5px;
    font-weight: 600;
}

/* 汉堡按钮 */
.menu-toggle {
    display: none;
    align-items: center;
    justify-content: center;
    width: 38px;
    height: 38px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.06);
    color: #ffffff;
    cursor: pointer;
}

/* 抽屉 */
.drawer-inner {
    display: flex;
    flex-direction: column;
    min-height: 100%;
    padding: 22px 20px;
    background: #0a1f1b;
    color: #ffffff;
}
.drawer-brand {
    display: flex;
    align-items: center;
    gap: 11px;
    padding-bottom: 22px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}
.drawer-close {
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    margin-left: auto;
    border: none;
    border-radius: 8px;
    background: rgba(255, 255, 255, 0.08);
    color: rgba(255, 255, 255, 0.8);
    cursor: pointer;
}
.drawer-links {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 20px 0;
}
.drawer-link {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 14px;
    border-radius: 10px;
    color: rgba(224, 238, 233, 0.72);
    font-size: 14px;
    font-weight: 500;
}
.drawer-link.active,
.drawer-link:hover {
    color: #ffffff;
    background: rgba(255, 255, 255, 0.08);
}
.drawer-link.active {
    box-shadow: inset 3px 0 0 #3dd6c0;
}
.drawer-footer {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-top: auto;
    padding-top: 20px;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
}
.drawer-user {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 8px;
}
.drawer-btn {
    width: 100%;
    margin-left: 0;
    background: rgba(255, 255, 255, 0.06);
    border-color: rgba(255, 255, 255, 0.12);
    color: rgba(255, 255, 255, 0.85);
}
.drawer-btn:hover {
    background: rgba(255, 255, 255, 0.12);
    border-color: rgba(255, 255, 255, 0.2);
    color: #ffffff;
}
.drawer-btn.is-danger {
    color: #ffb4ad;
    border-color: rgba(255, 120, 108, 0.3);
}

/* 响应式 */
@media (max-width: 1440px) {
    .live-clock {
        padding-right: 12px;
    }
    .nav-link {
        padding: 9px 11px;
        font-size: 13px;
    }
}

@media (max-width: 1180px) {
    .menu-toggle {
        display: inline-flex;
    }
    .navbar-inner {
        gap: 14px;
        width: calc(100% - 32px);
    }
    .nav-links {
        display: none;
    }
    .nav-right {
        gap: 12px;
    }
}

@media (max-width: 640px) {
    .live-clock {
        display: none;
    }
    .brand-name {
        font-size: 14.5px;
    }
    .brand-mark {
        width: 66px;
        height: 44px;
    }
    .user-trigger .user-name {
        display: none;
    }
    .user-trigger {
        padding: 4px;
        border-radius: 50%;
    }
}
</style>

<style>
/* 抽屉容器由 Element Plus 渲染在 body 下，需要全局样式 */
.nav-drawer .el-drawer__body {
    padding: 0;
    background: #0a1f1b;
}
</style>
