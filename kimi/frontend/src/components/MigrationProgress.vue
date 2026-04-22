<template>
  <div class="migration-progress">
    <div class="progress-header">
      <div class="header-left">
        <h3>{{ taskName || '迁移进度' }}</h3>
        <el-tag :type="getStatusType(status)" size="large">
          {{ getStatusText(status) }}
        </el-tag>
      </div>
      <div class="header-right">
        <el-button 
          v-if="status === 'running'" 
          type="danger" 
          size="small" 
          @click="handleCancel"
          :loading="cancelling"
        >
          <el-icon><Close /></el-icon>
          取消任务
        </el-button>
        <el-button 
          v-if="status === 'completed' || status === 'error' || status === 'cancelled'" 
          type="primary" 
          size="small"
          @click="$emit('restart')"
        >
          <el-icon><Refresh /></el-icon>
          重新开始
        </el-button>
      </div>
    </div>
    
    <div class="progress-stats-cards">
      <el-card class="stat-card" shadow="hover">
        <div class="stat-content">
          <div class="stat-icon progress-icon">
            <el-icon><DataLine /></el-icon>
          </div>
          <div class="stat-info">
            <div class="stat-value">{{ progress }}%</div>
            <div class="stat-label">迁移进度</div>
          </div>
        </div>
      </el-card>
      
      <el-card class="stat-card" shadow="hover">
        <div class="stat-content">
          <div class="stat-icon speed-icon">
            <el-icon><TrendCharts /></el-icon>
          </div>
          <div class="stat-info">
            <div class="stat-value">{{ formatSpeed(speed) }}</div>
            <div class="stat-label">传输速率</div>
          </div>
        </div>
      </el-card>
      
      <el-card class="stat-card" shadow="hover">
        <div class="stat-content">
          <div class="stat-icon time-icon">
            <el-icon><Timer /></el-icon>
          </div>
          <div class="stat-info">
            <div class="stat-value">{{ formatTime(elapsedSeconds) }}</div>
            <div class="stat-label">已用时间</div>
          </div>
        </div>
      </el-card>
      
      <el-card class="stat-card" shadow="hover">
        <div class="stat-content">
          <div class="stat-icon remaining-icon">
            <el-icon><Clock /></el-icon>
          </div>
          <div class="stat-info">
            <div class="stat-value">{{ formatTime(estimatedRemainingSeconds) }}</div>
            <div class="stat-label">预计剩余</div>
          </div>
        </div>
      </el-card>
    </div>
    
    <div class="progress-bar-container">
      <div class="progress-info">
        <div class="progress-info-item">
          <span class="label">已处理</span>
          <span class="value">{{ formatNumber(processedRows) }} 行</span>
        </div>
        <div class="progress-info-item">
          <span class="label">总计</span>
          <span class="value">{{ formatNumber(totalRows) }} 行</span>
        </div>
        <div class="progress-info-item" v-if="failedRows > 0">
          <span class="label">失败</span>
          <span class="value error">{{ formatNumber(failedRows) }} 行</span>
        </div>
      </div>
      
      <el-progress 
        :percentage="progress" 
        :status="getProgressStatus(status)"
        :stroke-width="24"
        :text-inside="true"
        :color="getProgressColor(status)"
      />
    </div>
    
    <div class="progress-logs">
      <div class="logs-header">
        <h4>
          <el-icon><Document /></el-icon>
          迁移日志
        </h4>
        <div class="logs-actions">
          <el-radio-group v-model="logFilter" size="small">
            <el-radio-button value="all">全部</el-radio-button>
            <el-radio-button value="info">信息</el-radio-button>
            <el-radio-button value="success">成功</el-radio-button>
            <el-radio-button value="warning">警告</el-radio-button>
            <el-radio-button value="error">错误</el-radio-button>
          </el-radio-group>
          <el-button type="text" size="small" @click="clearLogs" v-if="logs.length > 0">
            <el-icon><Delete /></el-icon>
            清空
          </el-button>
          <el-button type="text" size="small" @click="exportLogs" v-if="logs.length > 0">
            <el-icon><Download /></el-icon>
            导出
          </el-button>
        </div>
      </div>
      
      <div class="logs-container" ref="logsContainer">
        <div 
          v-for="(log, index) in filteredLogs" 
          :key="log.id || index"
          class="log-item"
          :class="`log-${log.log_type || log.type || 'info'}`"
        >
          <div class="log-icon">
            <el-icon v-if="(log.log_type || log.type) === 'success'"><CircleCheck /></el-icon>
            <el-icon v-else-if="(log.log_type || log.type) === 'warning'"><Warning /></el-icon>
            <el-icon v-else-if="(log.log_type || log.type) === 'error'"><CircleClose /></el-icon>
            <el-icon v-else><InfoFilled /></el-icon>
          </div>
          <div class="log-content">
            <div class="log-message">{{ log.message }}</div>
            <div class="log-meta">
              <span class="log-time">{{ formatLogTime(log.created_at || log.time) }}</span>
              <span class="log-details" v-if="log.details" @click="showLogDetails(log)">
                查看详情
              </span>
            </div>
          </div>
        </div>
        
        <div v-if="filteredLogs.length === 0" class="no-logs">
          <el-empty description="暂无日志信息" :image-size="80" />
        </div>
      </div>
    </div>
    
    <el-dialog
      v-model="showDetailsDialog"
      title="日志详情"
      width="700px"
    >
      <div class="log-details-content">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="日志类型">
            <el-tag :type="getLogTypeTag(selectedLog?.log_type || selectedLog?.type)">
              {{ getLogTypeText(selectedLog?.log_type || selectedLog?.type) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="消息">
            {{ selectedLog?.message }}
          </el-descriptions-item>
          <el-descriptions-item label="时间">
            {{ formatLogTime(selectedLog?.created_at || selectedLog?.time) }}
          </el-descriptions-item>
          <el-descriptions-item label="详情" v-if="selectedLog?.details">
            <pre class="details-text">{{ selectedLog?.details }}</pre>
          </el-descriptions-item>
        </el-descriptions>
      </div>
      <template #footer>
        <el-button @click="showDetailsDialog = false">关闭</el-button>
        <el-button type="primary" @click="copyLogDetails" v-if="selectedLog?.details">
          复制详情
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, watch, computed, nextTick, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { 
  Delete, Refresh, Download, Document, InfoFilled, 
  CircleCheck, Warning, CircleClose, Close, DataLine,
  TrendCharts, Timer, Clock
} from '@element-plus/icons-vue'
import { cancelMigrationTask, getMigrationTaskLogs } from '@/services/api'

const props = defineProps({
  taskId: {
    type: [Number, String],
    default: null
  },
  taskName: {
    type: String,
    default: ''
  },
  progress: {
    type: Number,
    default: 0
  },
  status: {
    type: String,
    default: 'pending'
  },
  totalRows: {
    type: Number,
    default: 0
  },
  processedRows: {
    type: Number,
    default: 0
  },
  failedRows: {
    type: Number,
    default: 0
  },
  speed: {
    type: Number,
    default: 0
  },
  elapsedSeconds: {
    type: Number,
    default: 0
  },
  estimatedRemainingSeconds: {
    type: Number,
    default: 0
  },
  logs: {
    type: Array,
    default: () => []
  },
  autoPoll: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['restart', 'clear-logs', 'cancel'])

const logsContainer = ref()
const logFilter = ref('all')
const cancelling = ref(false)
const showDetailsDialog = ref(false)
const selectedLog = ref(null)
let pollInterval = null

const filteredLogs = computed(() => {
  const allLogs = props.logs
  if (logFilter.value === 'all') {
    return [...allLogs].reverse()
  }
  return allLogs.filter(log => (log.log_type || log.type) === logFilter.value).reverse()
})

watch(() => props.logs, () => {
  nextTick(() => {
    if (logsContainer.value) {
      logsContainer.value.scrollTop = logsContainer.value.scrollHeight
    }
  })
}, { deep: true, immediate: true })

watch(() => props.autoPoll, (newVal) => {
  if (newVal && props.taskId) {
    startPolling()
  } else {
    stopPolling()
  }
})

const startPolling = () => {
  stopPolling()
  pollInterval = setInterval(async () => {
    if (props.taskId && props.status === 'running') {
      try {
        const response = await getMigrationTaskLogs(props.taskId, 50)
        if (response.success) {
          emit('logs-update', response.data)
        }
      } catch (e) {
        console.error('轮询日志失败:', e)
      }
    }
  }, 2000)
}

const stopPolling = () => {
  if (pollInterval) {
    clearInterval(pollInterval)
    pollInterval = null
  }
}

onUnmounted(() => {
  stopPolling()
})

const getStatusType = (status) => {
  const typeMap = {
    pending: 'info',
    running: 'warning',
    completed: 'success',
    error: 'danger',
    cancelled: 'info'
  }
  return typeMap[status] || 'info'
}

const getStatusText = (status) => {
  const textMap = {
    pending: '等待开始',
    running: '迁移中',
    completed: '迁移完成',
    error: '迁移失败',
    cancelled: '已取消'
  }
  return textMap[status] || '未知状态'
}

const getProgressStatus = (status) => {
  const statusMap = {
    pending: '',
    running: '',
    completed: 'success',
    error: 'exception',
    cancelled: 'exception'
  }
  return statusMap[status] || ''
}

const getProgressColor = (status) => {
  const colorMap = {
    running: '#409eff',
    completed: '#67c23a',
    error: '#f56c6c',
    cancelled: '#909399'
  }
  return colorMap[status] || '#409eff'
}

const formatNumber = (num) => {
  if (num === null || num === undefined) return '0'
  return num.toLocaleString('zh-CN')
}

const formatSpeed = (speed) => {
  if (!speed || speed === 0) return '0 行/秒'
  if (speed >= 10000) {
    return `${(speed / 1000).toFixed(1)} K行/秒`
  }
  return `${speed} 行/秒`
}

const formatTime = (seconds) => {
  if (!seconds || seconds === 0) return '--:--'
  
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const secs = seconds % 60
  
  if (hours > 0) {
    return `${hours}小时${minutes}分`
  } else if (minutes > 0) {
    return `${minutes}分${secs}秒`
  } else {
    return `${secs}秒`
  }
}

const formatLogTime = (time) => {
  if (!time) return ''
  const date = new Date(time)
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
}

const getLogTypeTag = (type) => {
  const map = {
    info: 'primary',
    success: 'success',
    warning: 'warning',
    error: 'danger'
  }
  return map[type] || 'info'
}

const getLogTypeText = (type) => {
  const map = {
    info: '信息',
    success: '成功',
    warning: '警告',
    error: '错误'
  }
  return map[type] || '信息'
}

const showLogDetails = (log) => {
  selectedLog.value = log
  showDetailsDialog.value = true
}

const copyLogDetails = async () => {
  if (selectedLog.value?.details) {
    try {
      await navigator.clipboard.writeText(selectedLog.value.details)
      ElMessage.success('已复制到剪贴板')
    } catch (e) {
      ElMessage.error('复制失败')
    }
  }
}

const handleCancel = async () => {
  if (!props.taskId) return
  
  try {
    await ElMessageBox.confirm(
      '确定要取消当前迁移任务吗？取消后将无法恢复。',
      '确认取消',
      {
        confirmButtonText: '确定取消',
        cancelButtonText: '继续迁移',
        type: 'warning'
      }
    )
    
    cancelling.value = true
    const response = await cancelMigrationTask(props.taskId)
    
    if (response.success) {
      ElMessage.success('任务已取消')
      emit('cancel')
    } else {
      ElMessage.error(response.message || '取消失败')
    }
  } catch (e) {
    if (e !== 'cancel') {
      ElMessage.error('取消失败')
    }
  } finally {
    cancelling.value = false
  }
}

const clearLogs = () => {
  emit('clear-logs')
  ElMessage.success('日志已清空')
}

const exportLogs = () => {
  const logContent = props.logs.map(log => {
    const time = formatLogTime(log.created_at || log.time)
    const type = log.log_type || log.type || 'info'
    const details = log.details ? `\n    详情: ${log.details}` : ''
    return `[${time}] [${type.toUpperCase()}] ${log.message}${details}`
  }).join('\n')
  
  const blob = new Blob([logContent], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `migration-logs-${new Date().toISOString().slice(0, 10)}.txt`
  link.click()
  
  URL.revokeObjectURL(url)
  ElMessage.success('日志导出成功')
}
</script>

<style scoped>
.migration-progress {
  padding: 0;
}

.progress-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding: 0 5px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 15px;
}

.header-left h3 {
  margin: 0;
  color: #303133;
  font-size: 18px;
}

.progress-stats-cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 15px;
  margin-bottom: 25px;
}

.stat-card {
  border-radius: 12px;
  overflow: hidden;
}

.stat-card :deep(.el-card__body) {
  padding: 16px 20px;
}

.stat-content {
  display: flex;
  align-items: center;
  gap: 15px;
}

.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
}

.progress-icon {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: #fff;
}

.speed-icon {
  background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
  color: #fff;
}

.time-icon {
  background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
  color: #fff;
}

.remaining-icon {
  background: linear-gradient(135deg, #43e97b 0%, #38f9d7 100%);
  color: #fff;
}

.stat-info {
  flex: 1;
}

.stat-value {
  font-size: 24px;
  font-weight: 700;
  color: #303133;
  line-height: 1.2;
}

.stat-label {
  font-size: 13px;
  color: #909399;
  margin-top: 4px;
}

.progress-bar-container {
  background: linear-gradient(135deg, #f5f7fa 0%, #e4e7ed 100%);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 25px;
}

.progress-info {
  display: flex;
  justify-content: space-between;
  margin-bottom: 15px;
}

.progress-info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.progress-info-item .label {
  font-size: 12px;
  color: #909399;
}

.progress-info-item .value {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.progress-info-item .value.error {
  color: #f56c6c;
}

.progress-logs {
  background: #fff;
  border-radius: 12px;
  border: 1px solid #e4e7ed;
  overflow: hidden;
}

.logs-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 15px 20px;
  background: linear-gradient(135deg, #f5f7fa 0%, #fafafa 100%);
  border-bottom: 1px solid #e4e7ed;
}

.logs-header h4 {
  margin: 0;
  color: #303133;
  display: flex;
  align-items: center;
  gap: 8px;
}

.logs-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.logs-container {
  height: 350px;
  overflow-y: auto;
  padding: 10px 15px;
  background: #fafafa;
}

.log-item {
  display: flex;
  gap: 12px;
  padding: 12px 15px;
  margin-bottom: 8px;
  background: #fff;
  border-radius: 8px;
  border-left: 3px solid #dcdfe6;
  transition: all 0.2s ease;
}

.log-item:hover {
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.log-item.log-info {
  border-left-color: #409eff;
}

.log-item.log-success {
  border-left-color: #67c23a;
}

.log-item.log-warning {
  border-left-color: #e6a23c;
}

.log-item.log-error {
  border-left-color: #f56c6c;
  background: #fef0f0;
}

.log-icon {
  font-size: 18px;
  flex-shrink: 0;
  margin-top: 2px;
}

.log-item.log-info .log-icon {
  color: #409eff;
}

.log-item.log-success .log-icon {
  color: #67c23a;
}

.log-item.log-warning .log-icon {
  color: #e6a23c;
}

.log-item.log-error .log-icon {
  color: #f56c6c;
}

.log-content {
  flex: 1;
  min-width: 0;
}

.log-message {
  font-size: 14px;
  color: #303133;
  line-height: 1.5;
  word-break: break-word;
}

.log-meta {
  display: flex;
  align-items: center;
  gap: 15px;
  margin-top: 6px;
}

.log-time {
  font-size: 12px;
  color: #909399;
}

.log-details {
  font-size: 12px;
  color: #409eff;
  cursor: pointer;
  text-decoration: underline;
}

.log-details:hover {
  color: #66b1ff;
}

.no-logs {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 200px;
}

.log-details-content {
  max-height: 400px;
  overflow-y: auto;
}

.details-text {
  margin: 0;
  padding: 10px;
  background: #f5f7fa;
  border-radius: 4px;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 250px;
  overflow-y: auto;
}

.logs-container::-webkit-scrollbar {
  width: 6px;
}

.logs-container::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 3px;
}

.logs-container::-webkit-scrollbar-thumb {
  background: #c1c1c1;
  border-radius: 3px;
}

.logs-container::-webkit-scrollbar-thumb:hover {
  background: #a8a8a8;
}

@media (max-width: 1200px) {
  .progress-stats-cards {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 768px) {
  .progress-stats-cards {
    grid-template-columns: 1fr;
  }
  
  .progress-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }
  
  .logs-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }
  
  .logs-actions {
    width: 100%;
    justify-content: space-between;
  }
}
</style>
