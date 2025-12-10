<template>
  <div class="migration-task-container">
    <el-card class="config-card">
      <template #header>
        <span>迁移任务配置</span>
      </template>
      <el-form :model="taskForm" label-width="120px">
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="源数据库">
              <el-select v-model="taskForm.sourceId" placeholder="请选择源数据库" @change="handleSourceChange">
                <el-option
                  v-for="ds in datasources"
                  :key="ds.id"
                  :label="ds.name"
                  :value="ds.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="目标数据库">
              <el-select v-model="taskForm.targetId" placeholder="请选择目标数据库" @change="handleTargetChange">
                <el-option
                  v-for="ds in datasources"
                  :key="ds.id"
                  :label="ds.name"
                  :value="ds.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="迁移类型">
          <el-checkbox-group v-model="taskForm.migrateType">
            <el-checkbox label="structure">结构迁移</el-checkbox>
            <el-checkbox label="data">数据迁移</el-checkbox>
          </el-checkbox-group>
        </el-form-item>

        <el-form-item label="选择表">
          <el-transfer
            v-model="taskForm.selectedTables"
            :data="sourceTables"
            :titles="['源数据库表', '已选择表']"
            :button-texts="['移除', '添加']"
            filterable
            :filter-placeholder="'请搜索表名'"
          />
        </el-form-item>

        <el-form-item>
          <el-button
            type="primary"
            size="large"
            @click="startMigration"
            :disabled="!canStartMigration"
            :loading="migrating"
          >
            开始迁移
          </el-button>
          <el-button size="large" @click="resetTask" style="margin-left: 10px;">
            重置配置
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="progress-card" style="margin-top: 20px;" v-if="showProgress">
      <template #header>
        <span>迁移进度</span>
      </template>
      <div v-if="migrating">
        <div v-for="(progress, tableName) in migrationProgress" :key="tableName" class="table-progress">
          <div class="table-name">{{ tableName }}</div>
          <el-progress :percentage="progress.percentage" :status="progress.status" />
          <div class="progress-text">{{ progress.message }}</div>
        </div>
        <div class="total-progress" style="margin-top: 20px;">
          <div>总进度</div>
          <el-progress :percentage="totalPercentage" :status="totalStatus" stroke-width="20" />
        </div>
      </div>
      <div v-else-if="migrationResult" class="result-container">
        <el-descriptions :column="2" border title="迁移结果">
          <el-descriptions-item label="总状态">
            <el-tag :type="migrationResult.success ? 'success' : 'danger'">
              {{ migrationResult.success ? '迁移成功' : '迁移失败' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="成功表数">{{ migrationResult.successCount }}</el-descriptions-item>
          <el-descriptions-item label="失败表数">{{ migrationResult.failCount }}</el-descriptions-item>
          <el-descriptions-item label="总记录数">{{ migrationResult.totalRecords }}</el-descriptions-item>
          <el-descriptions-item label="耗时" :span="2">{{ migrationResult.duration }} 秒</el-descriptions-item>
        </el-descriptions>
        <div class="log-container" style="margin-top: 20px;">
          <div class="log-title">迁移日志</div>
          <el-scrollbar height="300px" class="log-scroll">
            <div class="log-item" v-for="(log, index) in migrationLogs" :key="index">
              <span class="log-time">{{ log.time }}</span>
              <span class="log-content" :class="log.type">{{ log.content }}</span>
            </div>
          </el-scrollbar>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getDBClient } from '../utils/db'

const props = defineProps({
  datasources: {
    type: Array,
    default: () => []
  }
})

const taskForm = ref({
  sourceId: null,
  targetId: null,
  migrateType: [],
  selectedTables: []
})

const sourceTables = ref([])
const targetTables = ref([])
const migrating = ref(false)
const migrationProgress = ref({})
const migrationLogs = ref([])
const migrationResult = ref(null)

const sourceDB = ref(null)
const targetDB = ref(null)

const canStartMigration = computed(() => {
  return taskForm.sourceId && taskForm.targetId && 
         taskForm.migrateType.length > 0 && 
         taskForm.selectedTables.length > 0
})

const showProgress = computed(() => {
  return migrating.value || migrationResult.value
})

const totalPercentage = computed(() => {
  const tables = Object.values(migrationProgress.value)
  if (tables.length === 0) return 0
  const sum = tables.reduce((acc, curr) => acc + curr.percentage, 0)
  return Math.round(sum / tables.length)
})

const totalStatus = computed(() => {
  if (totalPercentage.value === 100) return 'success'
  if (Object.values(migrationProgress.value).some(p => p.status === 'exception')) return 'exception'
  return 'active'
})

const handleSourceChange = async (sourceId) => {
  if (!sourceId) return
  const source = props.datasources.find(ds => ds.id === sourceId)
  if (!source) return
  
  try {
    const client = getDBClient(source)
    const connectResult = await client.connect()
    if (!connectResult.success) {
      ElMessage.error('无法连接到源数据库')
      return
    }
    const tables = await client.getTables()
    sourceTables.value = tables.map(table => ({
      key: table,
      label: table
    }))
    await client.close()
  } catch (error) {
    ElMessage.error(`获取表失败：${error.message}`)
  }
}

const handleTargetChange = async (targetId) => {
  if (!targetId) return
  const target = props.datasources.find(ds => ds.id === targetId)
  if (!target) return
}

const startMigration = async () => {
  await ElMessageBox.confirm(
    '确认开始数据库迁移吗？请确保目标数据库有足够权限，迁移过程可能需要较长时间。',
    '确认迁移',
    {
      confirmButtonText: '开始迁移',
      cancelButtonText: '取消',
      type: 'warning'
    }
  )

  migrating.value = true
  migrationProgress.value = {}
  migrationLogs.value = []
  migrationResult.value = null

  const startTime = Date.now()
  let successCount = 0
  let failCount = 0
  let totalRecords = 0

  try {
    const source = props.datasources.find(ds => ds.id === taskForm.sourceId)
    const target = props.datasources.find(ds => ds.id === taskForm.targetId)

    const sourceClient = getDBClient(source)
    const targetClient = getDBClient(target)

    await sourceClient.connect()
    await targetClient.connect()

    addLog('info', '数据库连接成功，开始迁移任务')

    for (const tableName of taskForm.selectedTables) {
      migrationProgress.value[tableName] = {
        percentage: 0,
        status: 'active',
        message: '准备迁移'
      }

      try {
        addLog('info', `开始迁移表: ${tableName}`)
        migrationProgress.value[tableName].message = '正在迁移'

        let recordCount = 0

        // 结构迁移
        if (taskForm.migrateType.includes('structure')) {
          await migrateTableStructure(sourceClient, targetClient, tableName)
          migrationProgress.value[tableName].percentage = 50
        }

        // 数据迁移
        if (taskForm.migrateType.includes('data')) {
          recordCount = await migrateTableData(sourceClient, targetClient, tableName)
          totalRecords += recordCount
          migrationProgress.value[tableName].percentage = 100
        }

        migrationProgress.value[tableName].status = 'success'
        migrationProgress.value[tableName].message = `迁移成功 ${recordCount} 条记录`
        addLog('success', `表 ${tableName} 迁移成功，共 ${recordCount} 条记录`)
        successCount++
      } catch (error) {
        migrationProgress.value[tableName].status = 'exception'
        migrationProgress.value[tableName].message = `迁移失败: ${error.message}`
        addLog('error', `表 ${tableName} 迁移失败: ${error.message}`)
        failCount++
      }
    }

    await sourceClient.close()
    await targetClient.close()

    const duration = ((Date.now() - startTime) / 1000).toFixed(2)
    migrationResult.value = {
      success: failCount === 0,
      successCount,
      failCount,
      totalRecords,
      duration
    }

    addLog('info', `迁移任务完成，总耗时 ${duration} 秒`)
    ElMessage.success(`迁移完成！成功 ${successCount} 张表，失败 ${failCount} 张表`)
  } catch (error) {
    ElMessage.error(`迁移任务失败: ${error.message}`)
    addLog('error', `迁移任务失败: ${error.message}`)
  } finally {
    migrating.value = false
  }
}

const migrateTableStructure = async (sourceClient, targetClient, tableName) => {
  const schema = await sourceClient.getTableSchema(tableName)
  // 简化的DDL生成逻辑，实际项目中需要更完善的类型映射
  let createTableSQL = `CREATE TABLE ${tableName} (`
  const columns = []
  
  for (const column of schema) {
    let columnDef = `${column.COLUMN_NAME || column.Field} ${column.DATA_TYPE || column.Type}`
    if (column.IS_NULLABLE === 'NO' || column.Null === 'NO') {
      columnDef += ' NOT NULL'
    }
    if (column.COLUMN_DEFAULT || column.Default) {
      columnDef += ` DEFAULT ${column.COLUMN_DEFAULT || column.Default}`
    }
    columns.push(columnDef)
  }
  
  createTableSQL += columns.join(', ') + ')'
  await targetClient.executeSQL(createTableSQL)
}

const migrateTableData = async (sourceClient, targetClient, tableName) => {
  const totalCount = await sourceClient.getTotalCount(tableName)
  const pageSize = 1000
  const pages = Math.ceil(totalCount / pageSize)

  for (let page = 1; page <= pages; page++) {
    const data = await sourceClient.getTableData(tableName, page, pageSize)
    if (data.length === 0) continue

    const columns = Object.keys(data[0])
    const placeholders = columns.map(() => '?').join(',')
    const insertSQL = `INSERT INTO ${tableName} (${columns.join(',')}) VALUES (${placeholders})`

    for (const row of data) {
      const values = columns.map(col => row[col])
      await targetClient.executeSQL(insertSQL, values)
    }
  }

  return totalCount
}

const addLog = (type, content) => {
  const now = new Date()
  const time = `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}:${now.getSeconds().toString().padStart(2, '0')}`
  migrationLogs.value.push({ time, type, content })
}

const resetTask = () => {
  taskForm.value = {
    sourceId: null,
    targetId: null,
    migrateType: [],
    selectedTables: []
  }
  sourceTables.value = []
  migrationProgress.value = {}
  migrationLogs.value = []
  migrationResult.value = null
}
</script>

<style scoped>
.migration-task-container {
  max-width: 1400px;
  margin: 0 auto;
}

.config-card {
  max-width: 100%;
}

.progress-card {
  max-width: 100%;
}

.table-progress {
  margin-bottom: 20px;
}

.table-name {
  font-weight: bold;
  margin-bottom: 5px;
}

.progress-text {
  font-size: 12px;
  color: #666;
  margin-top: 5px;
}

.total-progress {
  margin-top: 30px;
}

.total-progress > div:first-child {
  font-weight: bold;
  margin-bottom: 10px;
}

.log-container {
  margin-top: 20px;
}

.log-title {
  font-weight: bold;
  margin-bottom: 10px;
}

.log-scroll {
  border: 1px solid #ebeef5;
  border-radius: 4px;
}

.log-item {
  padding: 8px 12px;
  border-bottom: 1px solid #f0f0f0;
}

.log-time {
  color: #909399;
  margin-right: 12px;
  font-size: 12px;
}

.log-content.success {
  color: #67c23a;
}

.log-content.error {
  color: #f56c6c;
}

.log-content.info {
  color: #606266;
}
</style>
