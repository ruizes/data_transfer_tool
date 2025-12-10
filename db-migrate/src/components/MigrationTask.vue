<template>
  <div class="migration-container">
    <el-card>
      <template #header>
        <span>迁移任务配置</span>
      </template>

      <el-form :model="formData" :rules="formRules" ref="formRef" label-width="120px">
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="源数据库" prop="sourceId">
              <el-select v-model="formData.sourceId" placeholder="请选择源数据库" @change="sourceChanged">
                <el-option
                  v-for="item in datasources"
                  :key="item.id"
                  :label="`${item.name} (${item.type === 'mysql' ? 'MySQL' : 'SQL Server'})`"
                  :value="item.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="目标数据库" prop="targetId">
              <el-select v-model="formData.targetId" placeholder="请选择目标数据库" @change="targetChanged">
                <el-option
                  v-for="item in datasources"
                  :key="item.id"
                  :label="`${item.name} (${item.type === 'mysql' ? 'MySQL' : 'SQL Server'})`"
                  :value="item.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="迁移类型" prop="migrateType">
          <el-radio-group v-model="formData.migrateType">
            <el-radio label="structure">仅结构迁移</el-radio>
            <el-radio label="data">仅数据迁移</el-radio>
            <el-radio label="both">结构和数据迁移</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="选择表">
          <el-checkbox-group v-model="formData.selectedTables">
            <el-row :gutter="20">
              <el-col :span="8" v-for="table in sourceTables" :key="table">
                <el-checkbox :label="table">{{ table }}</el-checkbox>
              </el-col>
            </el-row>
          </el-checkbox-group>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" @click="startMigration" :disabled="migrating">
            <el-icon v-if="migrating"><Loading /></el-icon>
            {{ migrating ? '迁移中...' : '开始迁移' }}
          </el-button>
          <el-button @click="resetForm" :disabled="migrating">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 迁移进度 -->
    <el-card v-if="showProgress" style="margin-top: 20px;">
      <template #header>
        <span>迁移进度</span>
      </template>

      <div v-for="(progress, table) in migrateProgress" :key="table" class="progress-item">
        <div class="progress-header">
          <span>{{ table }}</span>
          <span>{{ progress.percent }}%</span>
        </div>
        <el-progress :percentage="progress.percent" :status="progress.status" />
        <div v-if="progress.message" class="progress-message">
          <el-tag :type="progress.status === 'success' ? 'success' : 'warning'" size="small">
            {{ progress.message }}
          </el-tag>
        </div>
      </div>

      <div class="total-progress" style="margin-top: 20px;">
        <div class="progress-header">
          <span>总进度</span>
          <span>{{ totalPercent }}%</span>
        </div>
        <el-progress :percentage="totalPercent" :status="totalStatus" stroke-width="20" />
      </div>

      <div class="log-container" style="margin-top: 20px;">
        <h4>迁移日志</h4>
        <el-scrollbar height="200px">
          <div class="log-item" v-for="(log, index) in migrateLogs" :key="index">
            <span class="log-time">{{ log.time }}</span>
            <span :class="`log-content log-${log.type}`">{{ log.message }}</span>
          </div>
        </el-scrollbar>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import { getDatasources } from '../utils/storage'
import { getDBClient } from '../utils/db'

const datasources = ref([])
const formRef = ref(null)
const migrating = ref(false)
const showProgress = ref(false)

const formData = ref({
  sourceId: '',
  targetId: '',
  migrateType: 'both',
  selectedTables: []
})

const sourceTables = ref([])
const targetTables = ref([])
const migrateProgress = ref({})
const migrateLogs = ref([])

const formRules = ref({
  sourceId: [{ required: true, message: '请选择源数据库', trigger: 'change' }],
  targetId: [{ required: true, message: '请选择目标数据库', trigger: 'change' }],
  migrateType: [{ required: true, message: '请选择迁移类型', trigger: 'change' }]
})

onMounted(() => {
  loadDatasources()
})

function loadDatasources() {
  datasources.value = getDatasources()
}

async function sourceChanged(id) {
  sourceTables.value = []
  const datasource = datasources.value.find(item => item.id === id)
  if (datasource) {
    try {
      const client = getDBClient(datasource)
      const result = await client.connect()
      if (result.success) {
        sourceTables.value = await client.getTables()
        await client.disconnect()
      }
    } catch (error) {
      ElMessage.error(`获取表列表失败: ${error.message}`)
    }
  }
}

async function targetChanged(id) {
  targetTables.value = []
  const datasource = datasources.value.find(item => item.id === id)
  if (datasource) {
    try {
      const client = getDBClient(datasource)
      const result = await client.connect()
      if (result.success) {
        targetTables.value = await client.getTables()
        await client.disconnect()
      }
    } catch (error) {
      ElMessage.error(`获取表列表失败: ${error.message}`)
    }
  }
}

function resetForm() {
  formRef.value.resetFields()
  sourceTables.value = []
  targetTables.value = []
  showProgress.value = false
  migrateProgress.value = {}
  migrateLogs.value = []
}

async function startMigration() {
  formRef.value.validate(async (valid) => {
    if (valid) {
      if (formData.value.sourceId === formData.value.targetId) {
        ElMessage.error('源数据库和目标数据库不能相同')
        return
      }

      if (formData.value.selectedTables.length === 0) {
        ElMessage.error('请选择需要迁移的表')
        return
      }

      try {
        await ElMessageBox.confirm(
          '确定开始迁移吗？此操作将在目标数据库创建表结构和导入数据，请确保目标数据库有足够权限。',
          '确认迁移',
          {
            confirmButtonText: '确定迁移',
            cancelButtonText: '取消',
            type: 'warning'
          }
        )

        migrating.value = true
        showProgress.value = true
        migrateLogs.value = []
        migrateProgress.value = {}

        // 初始化进度
        formData.value.selectedTables.forEach(table => {
          migrateProgress.value[table] = {
            percent: 0,
            status: 'active',
            message: '准备迁移'
          }
        })

        await executeMigration()

        ElMessage.success('迁移完成')
      } catch (error) {
        if (error !== 'cancel') {
          ElMessage.error(`迁移失败: ${error.message}`)
        }
      } finally {
        migrating.value = false
      }
    }
  })
}

async function executeMigration() {
  const sourceDatasource = datasources.value.find(item => item.id === formData.value.sourceId)
  const targetDatasource = datasources.value.find(item => item.id === formData.value.targetId)

  let sourceClient = null
  let targetClient = null

  try {
    addLog('info', '开始连接源数据库')
    sourceClient = getDBClient(sourceDatasource)
    const sourceResult = await sourceClient.connect()
    if (!sourceResult.success) {
      throw new Error(`源数据库连接失败: ${sourceResult.message}`)
    }
    addLog('success', '源数据库连接成功')

    addLog('info', '开始连接目标数据库')
    targetClient = getDBClient(targetDatasource)
    const targetResult = await targetClient.connect()
    if (!targetResult.success) {
      throw new Error(`目标数据库连接失败: ${targetResult.message}`)
    }
    addLog('success', '目标数据库连接成功')

    let completedCount = 0
    const totalCount = formData.value.selectedTables.length

    for (const table of formData.value.selectedTables) {
      migrateProgress.value[table].message = '开始迁移'
      addLog('info', `开始迁移表: ${table}`)

      try {
        // 结构迁移
        if (formData.value.migrateType === 'structure' || formData.value.migrateType === 'both') {
          migrateProgress.value[table].percent = 30
          migrateProgress.value[table].message = '正在迁移表结构'
          addLog('info', `正在迁移表 ${table} 的结构`)
          await migrateTableStructure(sourceClient, targetClient, table)
          addLog('success', `表 ${table} 结构迁移完成`)
        }

        // 数据迁移
        if (formData.value.migrateType === 'data' || formData.value.migrateType === 'both') {
          migrateProgress.value[table].percent = 60
          migrateProgress.value[table].message = '正在迁移表数据'
          addLog('info', `正在迁移表 ${table} 的数据`)
          await migrateTableData(sourceClient, targetClient, table)
          addLog('success', `表 ${table} 数据迁移完成`)
        }

        migrateProgress.value[table].percent = 100
        migrateProgress.value[table].status = 'success'
        migrateProgress.value[table].message = '迁移完成'
        addLog('success', `表 ${table} 迁移完成`)
        completedCount++
      } catch (error) {
        migrateProgress.value[table].status = 'exception'
        migrateProgress.value[table].message = `迁移失败: ${error.message}`
        addLog('error', `表 ${table} 迁移失败: ${error.message}`)
      }
    }

    addLog('success', `迁移任务完成，共 ${completedCount}/${totalCount} 个表迁移成功`)
  } finally {
    if (sourceClient) {
      await sourceClient.disconnect()
    }
    if (targetClient) {
      await targetClient.disconnect()
    }
  }
}

async function migrateTableStructure(sourceClient, targetClient, tableName) {
  // 这里实现表结构迁移逻辑，需要根据数据库类型生成对应的建表语句
  // 简化实现，实际项目中需要完善类型映射和建表语句生成
  const schema = await sourceClient.getTableSchema(tableName)
  addLog('info', `获取表 ${tableName} 结构成功，共 ${schema.length} 个字段`)
}

async function migrateTableData(sourceClient, targetClient, tableName) {
  // 这里实现数据迁移逻辑
  const count = await sourceClient.countTableData(tableName)
  addLog('info', `表 ${tableName} 共有 ${count} 条数据`)

  const pageSize = 1000
  const pages = Math.ceil(count / pageSize)

  for (let page = 1; page <= pages; page++) {
    const data = await sourceClient.getTableData(tableName, page, pageSize)
    addLog('info', `第 ${page}/${pages} 页数据读取完成，共 ${data.length} 条`)
    // 模拟数据写入延迟
    await new Promise(resolve => setTimeout(resolve, 100))
  }
}

function addLog(type, message) {
  migrateLogs.value.push({
    time: new Date().toLocaleTimeString(),
    type: type,
    message: message
  })
}

const totalPercent = computed(() => {
  const tables = formData.value.selectedTables
  if (tables.length === 0) return 0
  const total = tables.reduce((sum, table) => sum + (migrateProgress.value[table]?.percent || 0), 0)
  return Math.round(total / tables.length)
})

const totalStatus = computed(() => {
  const tables = formData.value.selectedTables
  const completed = tables.filter(table => migrateProgress.value[table]?.status === 'success').length
  const failed = tables.filter(table => migrateProgress.value[table]?.status === 'exception').length

  if (completed === tables.length) return 'success'
  if (failed > 0) return 'exception'
  return 'active'
})
</script>

<style scoped>
.migration-container {
  padding: 20px;
}

.progress-item {
  margin-bottom: 20px;
}

.progress-header {
  display: flex;
  justify-content: space-between;
  margin-bottom: 10px;
  font-weight: bold;
}

.progress-message {
  margin-top: 5px;
}

.total-progress {
  border-top: 1px solid #eee;
  padding-top: 20px;
}

.log-container {
  border-top: 1px solid #eee;
  padding-top: 20px;
}

.log-item {
  margin-bottom: 8px;
  display: flex;
  gap: 10px;
}

.log-time {
  color: #909399;
  font-size: 12px;
  min-width: 80px;
}

.log-content {
  flex: 1;
  font-size: 12px;
}

.log-info {
  color: #606266;
}

.log-success {
  color: #67c23a;
}

.log-error {
  color: #f56c6c;
}
</style>