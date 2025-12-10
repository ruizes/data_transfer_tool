<template>
  <div class="app-container">
    <el-container style="height: 100vh;">
      <el-aside width="200px" style="background-color: #f5f7fa;">
        <el-menu
          default-active="1"
          class="el-menu-vertical-demo"
          @select="handleMenuSelect"
        >
          <el-menu-item index="1">
            <el-icon><Setting /></el-icon>
            <span>数据源管理</span>
          </el-menu-item>
          <el-menu-item index="2">
            <el-icon><List /></el-icon>
            <span>迁移任务</span>
          </el-menu-item>
        </el-menu>
      </el-aside>
      <el-container>
        <el-header style="background-color: #fff; border-bottom: 1px solid #e6e8eb;">
          <h1 style="margin: 0;">数据库迁移工具</h1>
        </el-header>
        <el-main>
          <DataSource v-if="activeMenu === '1'" />
          <MigrationTask v-if="activeMenu === '2'" />
        </el-main>
      </el-container>
    </el-container>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { Setting, List } from '@element-plus/icons-vue'
import DataSource from './components/DataSource.vue'
import MigrationTask from './components/MigrationTask.vue'

const activeMenu = ref('1')

const handleMenuSelect = (key) => {
  activeMenu.value = key
}
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body, #app {
  height: 100%;
}

.el-menu-vertical-demo:not(.el-menu--collapse) {
  width: 200px;
}
</style>