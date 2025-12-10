<template>
  <div class="app-container">
    <el-container>
      <el-header class="app-header">
        <h1>数据库迁移工具</h1>
      </el-header>
      <el-container>
        <el-aside width="200px" class="app-sidebar">
          <el-menu
            :default-active="activeMenu"
            mode="vertical"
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
        <el-main class="app-main">
          <DataSource v-if="activeMenu === '1'" @datasource-updated="handleDatasourceUpdated" />
          <MigrationTask v-else-if="activeMenu === '2'" :datasources="datasources" />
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
const datasources = ref([])

const handleMenuSelect = (key) => {
  activeMenu.value = key
}

const handleDatasourceUpdated = (newDatasources) => {
  datasources.value = newDatasources
}
</script>

<style scoped>
.app-container {
  width: 100vw;
  height: 100vh;
}

.app-header {
  background-color: #409eff;
  color: white;
  display: flex;
  align-items: center;
  padding: 0 20px;
}

.app-header h1 {
  margin: 0;
  font-size: 20px;
}

.app-sidebar {
  background-color: #f5f7fa;
}

.app-main {
  padding: 20px;
  background-color: #f5f7fa;
}
</style>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
}
</style>
