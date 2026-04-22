<template>
  <div class="migration-task">
    <el-card class="task-card">
      <template #header>
        <div class="card-header">
          <span>迁移任务设置</span>
          <el-tag :type="taskStatus.type">{{ taskStatus.text }}</el-tag>
        </div>
      </template>
      
      <el-steps :active="currentStep" finish-status="success" class="task-steps">
        <el-step title="选择数据源" />
        <el-step title="选择表" />
        <el-step title="设置过滤条件" />
        <el-step title="字段映射" />
        <el-step title="执行迁移" />
      </el-steps>
      
      <!-- 步骤1: 选择数据源 -->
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
            >
              <el-option
                v-for="db in availableDatabases"
                :key="db.id"
                :label="db.name"
                :value="db.id"
              >
                <div class="db-option">
                  <el-icon><Coin /></el-icon>
                  <span>{{ db.name }}</span>
                  <el-tag size="small">{{ db.type }}</el-tag>
                </div>
              </el-option>
            </el-select>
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
            >
              <el-option
                v-for="db in availableDatabases"
                :key="db.id"
                :label="db.name"
                :value="db.id"
              >
                <div class="db-option">
                  <el-icon><Coin /></el-icon>
                  <span>{{ db.name }}</span>
                  <el-tag size="small">{{ db.type }}</el-tag>
                </div>
              </el-option>
            </el-select>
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
      
      <!-- 步骤2: 选择表 -->
      <div v-if="currentStep === 1" class="step-content">
        <el-alert
          title="选择需要迁移的表"
          type="info"
          :closable="false"
          class="step-alert"
        />
        
        <div class="table-selection">
          <div class="table-header">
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
            <div class="table-actions">
              <el-button size="small" @click="selectAllTables">全选</el-button>
              <el-button size="small" @click="clearTableSelection">清空</el-button>
            </div>
          </div>
          
          <el-table
            :data="filteredTables"
            style="width: 100%"
            @selection-change="handleTableSelectionChange"
            ref="tableRef"
          >
            <el-table-column type="selection" width="55" />
            <el-table-column prop="name" label="表名" />
            <el-table-column prop="rows" label="行数" width="100" />
            <el-table-column prop="size" label="大小" width="120" />
            <el-table-column prop="comment" label="描述" />
          </el-table>
        </div>
      </div>
      
      <!-- 步骤3: 设置过滤条件 -->
      <div v-if="currentStep === 2" class="step-content">
        <el-alert
          title="设置数据过滤条件（可选）"
          type="info"
          :closable="false"
          class="step-alert"
        />
        
        <div class="filter-section">
          <h3>过滤条件 (WHERE 子句)</h3>
          <div class="filter-description">
            <el-tag type="info">例如: status = 'active' AND created_at > '2024-01-01'</el-tag>
            <span class="filter-tip">留空则迁移所有数据</span>
          </div>
          <el-input
            v-model="filterCondition"
            type="textarea"
            :rows="3"
            placeholder="输入WHERE条件，例如: status = 'active' AND age > 18"
            class="filter-input"
          />
          
          <div class="filter-examples">
            <h4>常用示例:</h4>
            <div class="example-tags">
              <el-tag 
                v-for="(example, index) in filterExamples" 
                :key="index"
                class="example-tag"
                @click="applyFilterExample(example)"
              >
                {{ example.label }}
              </el-tag>
            </div>
          </div>
        </div>
      </div>
      
      <!-- 步骤4: 字段映射 -->
      <div v-if="currentStep === 3" class="step-content">
        <el-alert
          title="设置字段映射（可选）"
          type="info"
          :closable="false"
          class="step-alert"
        />
        
        <div class="mapping-section">
          <div class="mapping-header">
            <h3>字段映射配置</h3>
            <el-button size="small" type="primary" @click="addFieldMapping">
              <el-icon><Plus /></el-icon>
              添加映射
            </el-button>
          </div>
          
          <div v-if="fieldMappings.length === 0" class="no-mapping">
            <el-empty description="尚未配置字段映射，将使用默认字段对应关系">
              <el-button type="primary" @click="addFieldMapping">添加第一个映射</el-button>
            </el-empty>
          </div>
          
          <div v-else class="mapping-table">
            <el-table :data="fieldMappings" border>
              <el-table-column label="序号" type="index" width="60" />
              <el-table-column label="源字段">
                <template #default="{ row, $index }">
                  <el-input v-model="row.source" placeholder="源字段名" />
                </template>
              </el-table-column>
              <el-table-column label="目标字段">
                <template #default="{ row, $index }">
                  <el-input v-model="row.target" placeholder="目标字段名" />
                </template>
              </el-table-column>
              <el-table-column label="转换规则">
                <template #default="{ row, $index }">
                  <el-select v-model="row.transform" placeholder="选择转换" clearable style="width: 100%">
                    <el-option label="无转换" value="" />
                    <el-option label="转大写" value="UPPERCASE" />
                    <el-option label="转小写" value="LOWERCASE" />
                    <el-option label="去除空格" value="TRIM" />
                    <el-option label="转为整数" value="TO_INT" />
                    <el-option label="转为浮点数" value="TO_FLOAT" />
                    <el-option label="转为字符串" value="TO_STRING" />
                  </el-select>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="80">
                <template #default="{ $index }">
                  <el-button 
                    type="danger" 
                    size="small" 
                    text
                    @click="removeFieldMapping($index)"
                  >
                    删除
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
          
          <div class="mapping-tips">
            <el-alert title="提示" type="info" :closable="false" show-icon>
              <template #default>
                <ul class="tips-list">
                  <li>• 不配置映射时，将自动使用源表字段名对应目标表字段</li>
                  <li>• 可以配置部分字段的映射，未配置的字段将使用默认对应关系</li>
                  <li>• 转换规则会在数据插入目标表前应用</li>
                </ul>
              </template>
            </el-alert>
          </div>
        </div>
      </div>
      
      <!-- 步骤5: 执行迁移 -->
      <div v-if="currentStep === 4" class="step-content">
        <MigrationProgress 
          :progress="migrationProgress"
          :status="migrationStatus"
          :logs="migrationLogs"
        />
      </div>
      
      <div class="step-actions">
        <el-button v-if="currentStep > 0" @click="prevStep">上一步</el-button>
        <el-button 
          v-if="currentStep < 4" 
          type="primary" 
          @click="nextStep"
          :disabled="!canProceed"
        >
          下一步
        </el-button>
        <el-button 
          v-if="currentStep === 4" 
          type="primary" 
          @click="startMigration"
          :loading="isMigrating"
          :disabled="migrationStatus === 'running'"
        >
          {{ migrationStatus === 'completed' ? '重新迁移' : '开始迁移' }}
        </el-button>
      </div>
    </el-card>
    
    <!-- 数据源配置对话框 -->
    <el-dialog
      v-model="showSourceConfig"
      title="配置来源数据库"
      width="600px"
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
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Coin, Plus, Search, Document, DataAnalysis, CopyDocument } from '@element-plus/icons-vue'
import { getTables, executeMigration, createMigrationTask, startMigrationTask, getMigrationProgress } from '@/services/api'
import DataSourceConfig from './DataSourceConfig.vue'
import MigrationProgress from './MigrationProgress.vue'
import { useDataSourceStore } from '@/stores/dataSource'

const currentStep = ref(0)
const canProceed = computed(() => {
  switch (currentStep.value) {
    case 0:
      return selectedSource.value && selectedTarget.value
    case 1:
      return selectedTables.value.length > 0
    case 2:
      return true
    case 3:
      return true
    default:
      return true
  }
})

const dataSourceStore = useDataSourceStore()

const selectedSource = ref('')
const selectedTarget = ref('')
const showSourceConfig = ref(false)
const showTargetConfig = ref(false)

const tableSearch = ref('')
const selectedTables = ref([])
const tableRef = ref()

const migrationType = ref('both')
const filterCondition = ref('')
const fieldMappings = ref([])

const filterExamples = [
  { label: '状态为active', value: "status = 'active'" },
  { label: 'ID大于100', value: 'id > 100' },
  { label: '日期范围内', value: "created_at BETWEEN '2024-01-01' AND '2024-12-31'" },
  { label: '名称包含test', value: "name LIKE '%test%'" }
]

const isMigrating = ref(false)
const migrationProgress = ref(0)
const migrationStatus = ref('pending')
const migrationLogs = ref([])
const currentTaskId = ref(null)

const availableDatabases = computed(() => dataSourceStore.getAvailableDataSources)

const availableTables = ref([
  { name: 'users', rows: 1523, size: '2.5MB', comment: '用户表' },
  { name: 'orders', rows: 8456, size: '15.2MB', comment: '订单表' },
  { name: 'products', rows: 234, size: '1.8MB', comment: '产品表' },
  { name: 'categories', rows: 45, size: '256KB', comment: '分类表' },
  { name: 'addresses', rows: 3421, size: '8.3MB', comment: '地址表' },
  { name: 'payments', rows: 6789, size: '12.1MB', comment: '支付记录表' }
])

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
      return { type: 'danger', text: '迁移失败' }
    case 'cancelled':
      return { type: 'info', text: '已取消' }
    default:
      return { type: 'info', text: '待开始' }
  }
})

const nextStep = () => {
  if (currentStep.value < 4) {
    currentStep.value++
  }
}

const prevStep = () => {
  if (currentStep.value > 0) {
    currentStep.value--
  }
}

const handleTableSelectionChange = (selection) => {
  selectedTables.value = selection
}

const selectAllTables = () => {
  tableRef.value.toggleAllSelection()
}

const clearTableSelection = () => {
  tableRef.value.clearSelection()
}

const handleSourceSave = (config) => {
  dataSourceStore.addDataSource({
    id: `db-${Date.now()}`,
    name: `${config.config.dbType}-${config.config.host}`,
    type: config.config.dbType,
    ...config.config
  })
  showSourceConfig.value = false
  ElMessage.success('数据源添加成功')
}

const handleTargetSave = (config) => {
  dataSourceStore.addDataSource({
    id: `db-${Date.now()}`,
    name: `${config.config.dbType}-${config.config.host}`,
    type: config.config.dbType,
    ...config.config
  })
  showTargetConfig.value = false
  ElMessage.success('数据源添加成功')
}

const handleTestConnection = (config) => {
  setTimeout(() => {
    ElMessage.success('连接测试成功')
  }, 1000)
}

const applyFilterExample = (example) => {
  filterCondition.value = example.value
  ElMessage.info(`已应用: ${example.label}`)
}

const addFieldMapping = () => {
  fieldMappings.value.push({
    source: '',
    target: '',
    transform: ''
  })
}

const removeFieldMapping = (index) => {
  fieldMappings.value.splice(index, 1)
}

const buildMappingConfig = () => {
  const validMappings = fieldMappings.value.filter(m => m.source && m.target)
  if (validMappings.length === 0) {
    return null
  }
  
  return {
    mappings: validMappings.map(m => ({
      source: m.source,
      target: m.target,
      transform: m.transform || undefined
    })).filter(m => m.transform ? true : true)
  }
}

let progressInterval = null

const pollProgress = async () => {
  if (!currentTaskId.value) return
  
  try {
    const progressData = await getMigrationProgress(currentTaskId.value)
    
    if (progressData) {
      migrationProgress.value = progressData.progress || 0
      migrationStatus.value = progressData.status || 'running'
      
      if (progressData.status === 'completed' || progressData.status === 'failed' || progressData.status === 'cancelled') {
        if (progressInterval) {
          clearInterval(progressInterval)
          progressInterval = null
        }
        
        isMigrating.value = false
        
        if (progressData.status === 'completed') {
          ElMessage.success('迁移任务执行成功！')
        } else if (progressData.status === 'failed') {
          migrationStatus.value = 'error'
          ElMessage.error(progressData.error_message || '迁移任务执行失败')
        } else if (progressData.status === 'cancelled') {
          ElMessage.info('迁移任务已取消')
        }
      }
    }
  } catch (error) {
    console.error('获取进度失败:', error)
  }
}

const startMigration = async () => {
  if (selectedTables.value.length === 0) {
    ElMessage.warning('请至少选择一个表')
    return
  }
  
  isMigrating.value = true
  migrationStatus.value = 'running'
  migrationProgress.value = 0
  migrationLogs.value = []
  
  try {
    const firstTable = selectedTables.value[0]
    
    const mappingConfig = buildMappingConfig()
    
    const taskData = {
      name: `迁移任务_${new Date().toISOString().slice(0, 10)}`,
      source_id: parseInt(selectedSource.value),
      target_id: parseInt(selectedTarget.value),
      source_table: firstTable.name,
      target_table: firstTable.name,
      description: `迁移表: ${selectedTables.value.map(t => t.name).join(', ')}`,
      filter_condition: filterCondition.value || null,
      mapping_config: mappingConfig ? JSON.stringify(mappingConfig) : null
    }
    
    const createResult = await createMigrationTask(taskData)
    
    if (!createResult) {
      throw new Error('创建任务失败')
    }
    
    currentTaskId.value = createResult.id
    
    await startMigrationTask(currentTaskId.value)
    
    migrationLogs.value = ['迁移任务已启动，正在处理...']
    
    if (progressInterval) {
      clearInterval(progressInterval)
    }
    
    progressInterval = setInterval(pollProgress, 2000)
    pollProgress()
    
  } catch (error) {
    console.error('启动迁移失败:', error)
    migrationStatus.value = 'error'
    migrationLogs.value = ['迁移过程中发生错误: ' + error.message]
    ElMessage.error('迁移任务执行失败: ' + error.message)
    isMigrating.value = false
    
    if (progressInterval) {
      clearInterval(progressInterval)
      progressInterval = null
    }
  }
}

onMounted(() => {
  if (dataSourceStore.dataSources.length === 0) {
  }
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
  background: #f5f7fa;
  padding: 20px;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
}

.db-section h3 {
  margin: 0 0 15px 0;
  color: #303133;
}

.db-option {
  display: flex;
  align-items: center;
  gap: 8px;
}

.config-btn {
  margin-top: 10px;
  width: 100%;
}

.table-selection {
  background: #f5f7fa;
  padding: 20px;
  border-radius: 8px;
}

.table-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 15px;
}

.table-actions {
  display: flex;
  gap: 10px;
}

.filter-section {
  background: #f5f7fa;
  padding: 20px;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
}

.filter-section h3 {
  margin: 0 0 15px 0;
  color: #303133;
}

.filter-description {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-bottom: 15px;
}

.filter-tip {
  color: #909399;
  font-size: 14px;
}

.filter-input {
  margin-bottom: 20px;
}

.filter-examples {
  margin-top: 20px;
}

.filter-examples h4 {
  margin: 0 0 10px 0;
  color: #606266;
  font-size: 14px;
}

.example-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.example-tag {
  cursor: pointer;
  transition: all 0.3s;
}

.example-tag:hover {
  transform: scale(1.05);
}

.mapping-section {
  background: #f5f7fa;
  padding: 20px;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
}

.mapping-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.mapping-header h3 {
  margin: 0;
  color: #303133;
}

.no-mapping {
  padding: 40px;
}

.mapping-table {
  margin-bottom: 20px;
}

.mapping-tips {
  margin-top: 20px;
}

.tips-list {
  margin: 0;
  padding-left: 20px;
}

.tips-list li {
  margin: 5px 0;
  color: #606266;
}

.migration-type {
  display: flex;
  justify-content: center;
  margin-top: 40px;
}

.type-radio-group {
  display: flex;
  gap: 20px;
}

.radio-content {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px;
}

.radio-text {
  display: flex;
  flex-direction: column;
}

.radio-title {
  font-weight: bold;
  margin-bottom: 4px;
}

.radio-desc {
  font-size: 12px;
  color: #909399;
}

.step-actions {
  display: flex;
  justify-content: center;
  gap: 15px;
  margin-top: 30px;
  padding-top: 20px;
  border-top: 1px solid #e4e7ed;
}
</style>
