<template>
  <div class="migration-task">
    <el-card class="task-card">
      <template #header>
        <div class="card-header">
          <span>迁移任务</span>
          <el-tag :type="taskStatus.type">{{ taskStatus.text }}</el-tag>
        </div>
      </template>
      
      <el-steps :active="currentStep" finish-status="success" class="task-steps">
        <el-step title="选择数据源" />
        <el-step title="选择表" />
        <el-step title="设置迁移类型" />
        <el-step title="执行迁移" />
      </el-steps>
      
      <div v-if="currentStep === 0" class="step-content">
        <el-alert
          title="请选择数据来源和目标数据库"
          type="info"
          :closable="false"
          class="step-alert"
        />
        
        <div class="database-selection">
          <div class="db-section">
            <h3>来源数据库</h3>
            <el-select 
              v-model="selectedSource" 
              placeholder="选择来源数据库"
              style="width: 100%"
              :loading="loadingDataSources"
              @change="handleSourceChange"
            >
              <el-option
                v-for="db in availableDataSources"
                :key="db.id"
                :label="db.name"
                :value="db.id"
              >
                <div class="db-option">
                  <el-icon><Coin /></el-icon>
                  <span>{{ db.name }}</span>
                  <el-tag size="small" :type="db.is_active ? 'success' : 'info'">
                    {{ db.db_type === 'mysql' ? 'MySQL' : db.db_type === 'sqlserver' ? 'SQL Server' : db.db_type }}
                  </el-tag>
                </div>
              </el-option>
            </el-select>
            <div class="db-info" v-if="selectedSourceData">
              <p><span>主机:</span> {{ selectedSourceData.host }}:{{ selectedSourceData.port }}</p>
              <p><span>数据库:</span> {{ selectedSourceData.database }}</p>
            </div>
            <el-button 
              type="primary" 
              size="small" 
              @click="showSourceConfig = true"
              class="config-btn"
            >
              <el-icon><Plus /></el-icon>
              添加数据源
            </el-button>
          </div>
          
          <div class="db-section">
            <h3>目标数据库</h3>
            <el-select 
              v-model="selectedTarget" 
              placeholder="选择目标数据库"
              style="width: 100%"
              :loading="loadingDataSources"
              @change="handleTargetChange"
            >
              <el-option
                v-for="db in availableDataSources"
                :key="db.id"
                :label="db.name"
                :value="db.id"
              >
                <div class="db-option">
                  <el-icon><Coin /></el-icon>
                  <span>{{ db.name }}</span>
                  <el-tag size="small" :type="db.is_active ? 'success' : 'info'">
                    {{ db.db_type === 'mysql' ? 'MySQL' : db.db_type === 'sqlserver' ? 'SQL Server' : db.db_type }}
                  </el-tag>
                </div>
              </el-option>
            </el-select>
            <div class="db-info" v-if="selectedTargetData">
              <p><span>主机:</span> {{ selectedTargetData.host }}:{{ selectedTargetData.port }}</p>
              <p><span>数据库:</span> {{ selectedTargetData.database }}</p>
            </div>
            <el-button 
              type="primary" 
              size="small" 
              @click="showTargetConfig = true"
              class="config-btn"
            >
              <el-icon><Plus /></el-icon>
              添加数据源
            </el-button>
          </div>
        </div>
      </div>
      
      <div v-if="currentStep === 1" class="step-content">
        <el-alert
          title="选择需要迁移的表（目前仅支持单表迁移）"
          type="info"
          :closable="false"
          class="step-alert"
        />
        
        <div class="table-selection">
          <div class="table-header">
            <div class="source-info">
              <el-tag type="primary">来源数据库: {{ selectedSourceData?.name }}</el-tag>
            </div>
            <el-input
              v-model="tableSearch"
              placeholder="搜索表名"
              style="width: 300px"
              clearable
            >
              <template #prefix>
                <el-icon><Search /></el-icon>
              </template>
            </el-input>
          </div>
          
          <el-table
            :data="filteredTables"
            style="width: 100%"
            @selection-change="handleTableSelectionChange"
            ref="tableRef"
            v-loading="loadingTables"
          >
            <el-table-column type="selection" width="55" />
            <el-table-column prop="name" label="表名" min-width="200">
              <template #default="scope">
                <div class="table-name-cell">
                  <el-icon><Document /></el-icon>
                  <span>{{ scope.row.name }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="rows" label="行数" width="120">
              <template #default="scope">
                <span v-if="scope.row.rows !== undefined">{{ scope.row.rows?.toLocaleString() }}</span>
                <span v-else>-</span>
              </template>
            </el-table-column>
            <el-table-column prop="comment" label="描述">
              <template #default="scope">
                <span v-if="scope.row.comment">{{ scope.row.comment }}</span>
                <span v-else class="text-muted">无描述</span>
              </template>
            </el-table-column>
          </el-table>
          
          <div class="selection-summary" v-if="selectedTables.length > 0">
            <span>已选择 <strong>{{ selectedTables.length }}</strong> 张表</span>
            <el-button size="small" type="primary" link @click="clearTableSelection">清空选择</el-button>
          </div>
        </div>
      </div>
      
      <div v-if="currentStep === 2" class="step-content">
        <el-alert
          title="选择迁移类型"
          type="info"
          :closable="false"
          class="step-alert"
        />
        
        <el-form :model="migrationConfig" label-width="120px" class="config-form">
          <el-form-item label="任务名称">
            <el-input 
              v-model="migrationConfig.name" 
              placeholder="请输入任务名称"
              maxlength="100"
              show-word-limit
            />
          </el-form-item>
          
          <el-form-item label="源表名">
            <el-input 
              v-model="migrationConfig.source_table" 
              placeholder="源数据库中的表名"
              :disabled="selectedTables.length > 0"
            />
            <div class="form-tip" v-if="selectedTables.length > 0">
              已从选择的表中自动填充: {{ selectedTables[0]?.name }}
            </div>
          </el-form-item>
          
          <el-form-item label="目标表名">
            <el-input 
              v-model="migrationConfig.target_table" 
              placeholder="目标数据库中的表名（留空则与源表名相同）"
            />
          </el-form-item>
          
          <el-form-item label="迁移类型">
            <el-radio-group v-model="migrationType" class="type-radio-group">
              <el-radio label="structure" border>
                <div class="radio-content">
                  <el-icon><Document /></el-icon>
                  <div class="radio-text">
                    <div class="radio-title">结构迁移</div>
                    <div class="radio-desc">仅迁移表结构，不包含数据</div>
                  </div>
                </div>
              </el-radio>
              <el-radio label="data" border>
                <div class="radio-content">
                  <el-icon><DataAnalysis /></el-icon>
                  <div class="radio-text">
                    <div class="radio-title">数据迁移</div>
                    <div class="radio-desc">迁移表结构和所有数据</div>
                  </div>
                </div>
              </el-radio>
              <el-radio label="both" border>
                <div class="radio-content">
                  <el-icon><CopyDocument /></el-icon>
                  <div class="radio-text">
                    <div class="radio-title">结构和数据</div>
                    <div class="radio-desc">同时迁移表结构和数据</div>
                  </div>
                </div>
              </el-radio>
            </el-radio-group>
          </el-form-item>
          
          <el-form-item label="过滤条件">
            <el-input 
              v-model="migrationConfig.filter_condition" 
              type="textarea"
              :rows="2"
              placeholder="可选：WHERE条件（例如: status = 1 AND created_at > '2024-01-01'）"
            />
          </el-form-item>
          
          <el-form-item label="描述">
            <el-input 
              v-model="migrationConfig.description" 
              type="textarea"
              :rows="2"
              placeholder="任务描述（可选）"
            />
          </el-form-item>
        </el-form>
      </div>
      
      <div v-if="currentStep === 3" class="step-content">
        <MigrationProgress 
          :task-id="currentTaskId"
          :task-name="migrationConfig.name"
          :progress="migrationProgress"
          :status="migrationStatus"
          :total-rows="migrationStats.total_rows"
          :processed-rows="migrationStats.processed_rows"
          :failed-rows="migrationStats.failed_rows"
          :speed="migrationStats.speed"
          :elapsed-seconds="migrationStats.elapsed_seconds"
          :estimated-remaining-seconds="migrationStats.estimated_remaining_seconds"
          :logs="migrationLogs"
          :auto-poll="migrationStatus === 'running'"
          @restart="handleRestart"
          @cancel="handleCancelTask"
          @logs-update="handleLogsUpdate"
        />
      </div>
      
      <div class="step-actions">
        <el-button v-if="currentStep > 0" @click="prevStep">
          <el-icon><ArrowLeft /></el-icon>
          上一步
        </el-button>
        <el-button 
          v-if="currentStep < 3" 
          type="primary" 
          @click="nextStep"
          :disabled="!canProceed"
          :loading="loadingNext"
        >
          下一步
          <el-icon><ArrowRight /></el-icon>
        </el-button>
        <el-button 
          v-if="currentStep === 3 && migrationStatus !== 'running'" 
          type="primary" 
          @click="startMigration"
          :loading="isMigrating"
          :disabled="migrationStatus === 'running'"
        >
          <el-icon><VideoPlay /></el-icon>
          {{ getStartButtonText() }}
        </el-button>
      </div>
    </el-card>
    
    <el-dialog
      v-model="showSourceConfig"
      title="配置来源数据库"
      width="600px"
      @close="resetDataSourceForm"
    >
      <DataSourceConfig 
        config-type="source"
        @save="handleSourceSave"
        @test-connection="handleTestConnection"
      />
    </el-dialog>
    
    <el-dialog
      v-model="showTargetConfig"
      title="配置目标数据库"
      width="600px"
      @close="resetDataSourceForm"
    >
      <DataSourceConfig 
        config-type="target"
        @save="handleTargetSave"
        @test-connection="handleTestConnection"
      />
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { 
  Coin, Plus, Search, Document, DataAnalysis, CopyDocument,
  ArrowLeft, ArrowRight, VideoPlay
} from '@element-plus/icons-vue'
import { 
  getTables, 
  saveDataSource, 
  getDataSources, 
  createMigrationTask,
  startMigrationTask,
  getMigrationProgress,
  testConnection as testConnectionApi
} from '@/services/api'
import DataSourceConfig from './DataSourceConfig.vue'
import MigrationProgress from './MigrationProgress.vue'

const currentStep = ref(0)
const loadingNext = ref(false)
const loadingDataSources = ref(false)
const loadingTables = ref(false)
const isMigrating = ref(false)

const selectedSource = ref(null)
const selectedTarget = ref(null)
const showSourceConfig = ref(false)
const showTargetConfig = ref(false)

const tableSearch = ref('')
const selectedTables = ref([])
const tableRef = ref()

const migrationType = ref('both')
const migrationConfig = reactive({
  name: '',
  source_table: '',
  target_table: '',
  filter_condition: '',
  description: ''
})

const currentTaskId = ref(null)
const migrationProgress = ref(0)
const migrationStatus = ref('pending')
const migrationLogs = ref([])
const migrationStats = reactive({
  total_rows: 0,
  processed_rows: 0,
  failed_rows: 0,
  speed: 0,
  elapsed_seconds: 0,
  estimated_remaining_seconds: 0
})

const availableDataSources = ref([])
const availableTables = ref([])

let pollInterval = null

const canProceed = computed(() => {
  switch (currentStep.value) {
    case 0:
      return selectedSource.value && selectedTarget.value && selectedSource.value !== selectedTarget.value
    case 1:
      return selectedTables.value.length > 0 || migrationConfig.source_table
    case 2:
      return migrationConfig.name && (migrationConfig.source_table || selectedTables.value.length > 0)
    default:
      return true
  }
})

const selectedSourceData = computed(() => {
  return availableDataSources.value.find(ds => ds.id === selectedSource.value)
})

const selectedTargetData = computed(() => {
  return availableDataSources.value.find(ds => ds.id === selectedTarget.value)
})

const filteredTables = computed(() => {
  if (!tableSearch.value) return availableTables.value
  return availableTables.value.filter(table => 
    table.name.toLowerCase().includes(tableSearch.value.toLowerCase())
  )
})

const taskStatus = computed(() => {
  switch (migrationStatus.value) {
    case 'running':
      return { type: 'warning', text: '迁移中' }
    case 'completed':
      return { type: 'success', text: '已完成' }
    case 'error':
    case 'failed':
      return { type: 'danger', text: '迁移失败' }
    case 'cancelled':
      return { type: 'info', text: '已取消' }
    default:
      return { type: 'info', text: '待开始' }
  }
})

const nextStep = async () => {
  if (currentStep.value === 0 && selectedSource.value) {
    loadingNext.value = true
    try {
      await loadTables(selectedSource.value)
      currentStep.value++
    } finally {
      loadingNext.value = false
    }
  } else if (currentStep.value < 3) {
    if (currentStep.value === 1 && selectedTables.value.length > 0) {
      migrationConfig.source_table = selectedTables.value[0].name
      if (!migrationConfig.target_table) {
        migrationConfig.target_table = selectedTables.value[0].name
      }
    }
    if (currentStep.value === 2 && !migrationConfig.name) {
      migrationConfig.name = `迁移任务_${Date.now()}`
    }
    currentStep.value++
  }
}

const prevStep = () => {
  if (currentStep.value > 0) {
    currentStep.value--
  }
}

const handleTableSelectionChange = (selection) => {
  if (selection.length > 0) {
    selectedTables.value = [selection[selection.length - 1]]
  } else {
    selectedTables.value = []
  }
}

const clearTableSelection = () => {
  if (tableRef.value) {
    tableRef.value.clearSelection()
  }
  selectedTables.value = []
}

const handleSourceChange = async (sourceId) => {
  if (sourceId) {
    await loadTables(sourceId)
  }
}

const handleTargetChange = (targetId) => {
}

const loadDataSources = async () => {
  loadingDataSources.value = true
  try {
    const response = await getDataSources()
    if (response.success) {
      availableDataSources.value = response.data || []
    } else {
      ElMessage.error(response.message || '加载数据源失败')
    }
  } catch (error) {
    console.error('加载数据源失败:', error)
  } finally {
    loadingDataSources.value = false
  }
}

const loadTables = async (datasourceId) => {
  loadingTables.value = true
  availableTables.value = []
  try {
    const response = await getTables(datasourceId)
    if (response.success) {
      availableTables.value = response.data || []
      if (availableTables.value.length === 0) {
        ElMessage.warning('该数据库中没有找到表')
      }
    } else {
      ElMessage.error(response.message || '加载表列表失败')
    }
  } catch (error) {
    console.error('加载表列表失败:', error)
    ElMessage.error('加载表列表失败')
  } finally {
    loadingTables.value = false
  }
}

const handleSourceSave = async (config) => {
  try {
    const data = {
      name: `${config.config.dbType}_${config.config.host}_${Date.now()}`,
      db_type: config.config.dbType,
      host: config.config.host,
      port: config.config.port,
      database: config.config.database,
      username: config.config.username,
      password: config.config.password,
      is_active: true
    }
    
    const response = await saveDataSource(data)
    if (response.success) {
      ElMessage.success('数据源添加成功')
      showSourceConfig.value = false
      await loadDataSources()
      selectedSource.value = response.data.id
    } else {
      ElMessage.error(response.message || '添加失败')
    }
  } catch (error) {
    console.error('保存数据源失败:', error)
    ElMessage.error('保存失败')
  }
}

const handleTargetSave = async (config) => {
  try {
    const data = {
      name: `${config.config.dbType}_${config.config.host}_${Date.now()}`,
      db_type: config.config.dbType,
      host: config.config.host,
      port: config.config.port,
      database: config.config.database,
      username: config.config.username,
      password: config.config.password,
      is_active: true
    }
    
    const response = await saveDataSource(data)
    if (response.success) {
      ElMessage.success('数据源添加成功')
      showTargetConfig.value = false
      await loadDataSources()
      selectedTarget.value = response.data.id
    } else {
      ElMessage.error(response.message || '添加失败')
    }
  } catch (error) {
    console.error('保存数据源失败:', error)
    ElMessage.error('保存失败')
  }
}

const handleTestConnection = async (config) => {
  try {
    const testConfig = {
      db_type: config.config.dbType,
      host: config.config.host,
      port: config.config.port,
      database: config.config.database,
      username: config.config.username,
      password: config.config.password
    }
    const response = await testConnectionApi(testConfig)
    if (response.success) {
      ElMessage.success('连接测试成功')
    } else {
      ElMessage.error(response.message || '连接失败')
    }
  } catch (error) {
    console.error('连接测试失败:', error)
    ElMessage.error('连接测试失败')
  }
}

const resetDataSourceForm = () => {
}

const getStartButtonText = () => {
  if (migrationStatus.value === 'completed') {
    return '重新迁移'
  }
  if (migrationStatus.value === 'error' || migrationStatus.value === 'failed' || migrationStatus.value === 'cancelled') {
    return '重新开始'
  }
  return '开始迁移'
}

const startMigration = async () => {
  isMigrating.value = true
  migrationStatus.value = 'running'
  migrationProgress.value = 0
  migrationLogs.value = []
  migrationStats.total_rows = 0
  migrationStats.processed_rows = 0
  migrationStats.failed_rows = 0
  migrationStats.speed = 0
  migrationStats.elapsed_seconds = 0
  migrationStats.estimated_remaining_seconds = 0
  
  try {
    const taskData = {
      name: migrationConfig.name || `迁移任务_${Date.now()}`,
      source_id: selectedSource.value,
      target_id: selectedTarget.value,
      source_table: migrationConfig.source_table || selectedTables.value[0]?.name,
      target_table: migrationConfig.target_table || migrationConfig.source_table || selectedTables.value[0]?.name,
      description: migrationConfig.description,
      filter_condition: migrationConfig.filter_condition
    }
    
    if (!taskData.source_table) {
      throw new Error('请选择要迁移的表')
    }
    
    migrationLogs.value.push({
      id: Date.now(),
      log_type: 'info',
      message: '正在创建迁移任务...',
      created_at: new Date().toISOString()
    })
    
    const createResponse = await createMigrationTask(taskData)
    
    if (!createResponse.success) {
      throw new Error(createResponse.message || '创建任务失败')
    }
    
    currentTaskId.value = createResponse.data.id
    
    migrationLogs.value.push({
      id: Date.now() + 1,
      log_type: 'success',
      message: `任务创建成功，任务ID: ${currentTaskId.value}`,
      created_at: new Date().toISOString()
    })
    
    migrationLogs.value.push({
      id: Date.now() + 2,
      log_type: 'info',
      message: '正在启动迁移任务...',
      created_at: new Date().toISOString()
    })
    
    const startResponse = await startMigrationTask(currentTaskId.value)
    
    if (!startResponse.success) {
      throw new Error(startResponse.message || '启动任务失败')
    }
    
    migrationLogs.value.push({
      id: Date.now() + 3,
      log_type: 'success',
      message: '迁移任务已启动',
      created_at: new Date().toISOString()
    })
    
    startPolling()
    
  } catch (error) {
    migrationStatus.value = 'error'
    migrationLogs.value.push({
      id: Date.now(),
      log_type: 'error',
      message: error.message || '迁移任务启动失败',
      created_at: new Date().toISOString()
    })
    ElMessage.error(error.message || '迁移任务启动失败')
  } finally {
    isMigrating.value = false
  }
}

const startPolling = () => {
  stopPolling()
  pollInterval = setInterval(async () => {
    if (!currentTaskId.value) {
      stopPolling()
      return
    }
    
    try {
      const response = await getMigrationProgress(currentTaskId.value)
      
      if (response.success && response.data) {
        const data = response.data
        
        migrationProgress.value = data.progress || 0
        migrationStatus.value = data.status || 'running'
        migrationStats.total_rows = data.total_rows || 0
        migrationStats.processed_rows = data.processed_rows || 0
        migrationStats.failed_rows = data.failed_rows || 0
        migrationStats.speed = data.speed || 0
        migrationStats.elapsed_seconds = data.elapsed_seconds || 0
        migrationStats.estimated_remaining_seconds = data.estimated_remaining_seconds || 0
        
        if (data.logs && data.logs.length > 0) {
          const existingIds = new Set(migrationLogs.value.map(l => l.id))
          const newLogs = data.logs.filter(l => !existingIds.has(l.id))
          if (newLogs.length > 0) {
            migrationLogs.value = [...migrationLogs.value, ...newLogs]
          }
        }
        
        if (data.status === 'completed' || data.status === 'failed' || data.status === 'cancelled' || data.status === 'error') {
          stopPolling()
          
          if (data.status === 'completed') {
            ElMessage.success('迁移任务完成！')
          } else if (data.status === 'failed' || data.status === 'error') {
            ElMessage.error('迁移任务失败: ' + (data.error_message || '未知错误'))
          } else if (data.status === 'cancelled') {
            ElMessage.warning('迁移任务已取消')
          }
        }
      }
    } catch (error) {
      console.error('轮询进度失败:', error)
    }
  }, 2000)
}

const stopPolling = () => {
  if (pollInterval) {
    clearInterval(pollInterval)
    pollInterval = null
  }
}

const handleRestart = () => {
  migrationStatus.value = 'pending'
  migrationProgress.value = 0
  migrationLogs.value = []
  currentTaskId.value = null
  migrationStats.total_rows = 0
  migrationStats.processed_rows = 0
  migrationStats.failed_rows = 0
  migrationStats.speed = 0
  migrationStats.elapsed_seconds = 0
  migrationStats.estimated_remaining_seconds = 0
}

const handleCancelTask = async () => {
  stopPolling()
  migrationStatus.value = 'cancelled'
}

const handleLogsUpdate = (newLogs) => {
  if (newLogs && newLogs.length > 0) {
    const existingIds = new Set(migrationLogs.value.map(l => l.id))
    const logsToAdd = newLogs.filter(l => !existingIds.has(l.id))
    if (logsToAdd.length > 0) {
      migrationLogs.value = [...migrationLogs.value, ...logsToAdd]
    }
  }
}

onMounted(() => {
  loadDataSources()
})

onUnmounted(() => {
  stopPolling()
})
</script>

<style scoped>
.migration-task {
  max-width: 1200px;
  margin: 0 auto;
}

.task-card {
  margin-bottom: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.task-steps {
  margin-bottom: 30px;
}

.step-content {
  min-height: 400px;
}

.step-alert {
  margin-bottom: 20px;
}

.database-selection {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 30px;
  margin-top: 20px;
}

.db-section {
  background: linear-gradient(135deg, #f5f7fa 0%, #e4e7ed 100%);
  padding: 24px;
  border-radius: 12px;
  border: 1px solid #e4e7ed;
}

.db-section h3 {
  margin: 0 0 15px 0;
  color: #303133;
  font-size: 16px;
  font-weight: 600;
}

.db-option {
  display: flex;
  align-items: center;
  gap: 8px;
}

.db-info {
  margin-top: 12px;
  padding: 10px;
  background: #fff;
  border-radius: 8px;
  font-size: 13px;
}

.db-info p {
  margin: 4px 0;
  display: flex;
}

.db-info span {
  color: #909399;
  margin-right: 8px;
  min-width: 50px;
}

.config-btn {
  margin-top: 12px;
  width: 100%;
}

.table-selection {
  background: linear-gradient(135deg, #f5f7fa 0%, #e4e7ed 100%);
  padding: 24px;
  border-radius: 12px;
}

.table-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 15px;
}

.source-info {
  display: flex;
  align-items: center;
  gap: 10px;
}

.table-name-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.table-name-cell .el-icon {
  color: #409eff;
}

.text-muted {
  color: #c0c4cc;
}

.selection-summary {
  margin-top: 15px;
  padding: 12px;
  background: #ecf5ff;
  border-radius: 8px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.config-form {
  max-width: 700px;
  margin: 0 auto;
  padding: 20px;
}

.form-tip {
  margin-top: 8px;
  font-size: 12px;
  color: #67c23a;
}

.migration-type {
  display: flex;
  justify-content: center;
  margin-top: 20px;
}

.type-radio-group {
  display: flex;
  gap: 20px;
  width: 100%;
}

.type-radio-group :deep(.el-radio) {
  flex: 1;
  margin-right: 0;
}

.type-radio-group :deep(.el-radio__label) {
  display: block;
  padding: 0;
}

.radio-content {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 15px;
}

.radio-content .el-icon {
  font-size: 28px;
  color: #409eff;
  margin-top: 4px;
}

.radio-text {
  display: flex;
  flex-direction: column;
}

.radio-title {
  font-weight: 600;
  margin-bottom: 4px;
  color: #303133;
}

.radio-desc {
  font-size: 12px;
  color: #909399;
  line-height: 1.5;
}

.step-actions {
  display: flex;
  justify-content: center;
  gap: 15px;
  margin-top: 30px;
  padding-top: 20px;
  border-top: 1px solid #e4e7ed;
}

@media (max-width: 768px) {
  .database-selection {
    grid-template-columns: 1fr;
    gap: 20px;
  }
  
  .table-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }
  
  .type-radio-group {
    flex-direction: column;
  }
  
  .radio-content {
    padding: 10px;
  }
}
</style>
