<template>
    <div class="login-page">
        <div class="login-card">
            <div class="login-brand">
                <img class="login-logo" src="../static/newfish_logo.png" alt="智慧渔业" />
                <h1 class="login-title">智慧渔业养殖管理系统</h1>
            </div>

            <el-form class="login-form" @submit.prevent="handleLogin">
                <div class="field">
                    <span class="field-label">账号</span>
                    <el-input
                        v-model="form.username"
                        placeholder="请输入账号"
                        size="large"
                        :prefix-icon="User"
                        clearable
                    />
                </div>
                <div class="field">
                    <span class="field-label">密码</span>
                    <el-input
                        v-model="form.password"
                        type="password"
                        placeholder="请输入密码"
                        size="large"
                        :prefix-icon="Lock"
                        show-password
                        @keyup.enter="handleLogin"
                    />
                </div>

                <el-alert
                    v-if="errorMessage"
                    :title="errorMessage"
                    type="error"
                    :closable="false"
                    show-icon
                    class="login-alert"
                />

                <el-button
                    type="primary"
                    size="large"
                    class="login-btn"
                    :loading="loading"
                    @click="handleLogin"
                >
                    登录
                </el-button>
            </el-form>

            <p class="login-tip">默认账号 admin / admin123</p>
        </div>
    </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Lock, User } from '@element-plus/icons-vue'
import { login } from '@/services/api'

const router = useRouter()
const route = useRoute()

const form = reactive({
    username: 'admin',
    password: ''
})
const loading = ref(false)
const errorMessage = ref('')

async function handleLogin() {
    const username = form.username.trim()
    if (!username || !form.password) {
        errorMessage.value = '请输入用户名和密码'
        return
    }

    loading.value = true
    errorMessage.value = ''
    try {
        const result = await login(username, form.password)
        if (result.success) {
            // 登录成功后回到原本要访问的页面
            const redirect = typeof route.query.redirect === 'string'
                ? route.query.redirect
                : '/home'
            router.replace(redirect)
        } else {
            errorMessage.value = result.message || '登录失败'
        }
    } finally {
        loading.value = false
    }
}
</script>

<style scoped>
.login-page {
    display: grid;
    place-items: center;
    min-height: 100vh;
    padding: 24px;
    background: var(--bg-gradient);
}

.login-card {
    width: 100%;
    max-width: 400px;
    padding: 40px 36px 26px;
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 20px;
    box-shadow: var(--shadow-card);
}

.login-brand {
    margin-bottom: 28px;
    text-align: center;
}
.login-logo {
    width: 60px;
    height: 42px;
    margin-bottom: 16px;
    object-fit: contain;
}
.login-title {
    color: var(--text);
    font-size: 19px;
    font-weight: 700;
    letter-spacing: -0.01em;
    line-height: 1.4;
}

.login-form {
    display: flex;
    flex-direction: column;
    gap: 16px;
}
.field {
    display: flex;
    flex-direction: column;
    gap: 7px;
}
.field-label {
    color: var(--text-2);
    font-size: 12px;
    font-weight: 600;
}
.field :deep(.el-input__wrapper) {
    padding: 2px 14px;
    border-radius: 10px;
    background: var(--surface-2);
    box-shadow: 0 0 0 1px var(--line) inset;
}
.field :deep(.el-input__wrapper.is-focus) {
    background: var(--surface);
}
.field :deep(.el-input__inner) {
    height: 42px;
    font-size: 14px;
}
.login-alert {
    border-radius: 10px;
}
.login-btn {
    height: 46px;
    margin-top: 4px;
    border-radius: 10px;
    font-size: 14px;
    letter-spacing: 0.06em;
}
.login-tip {
    margin-top: 22px;
    color: var(--text-3);
    font-size: 11.5px;
    text-align: center;
}

@media (max-width: 480px) {
    .login-page {
        padding: 16px;
    }
    .login-card {
        padding: 32px 24px 22px;
        border-radius: 16px;
    }
}
</style>
