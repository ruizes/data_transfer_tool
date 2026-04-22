<template>
  <div class="migration-task">
    <h2>迁移任务管理</h2>
    
    <el-tabs v-model="activeTab">
      <el-tab-pane label="创建任务" name="create">
        <el-form :model="migrationTask" label-width="120px" class="form">
          <el-form-item label="任务名称" required>
            <el-input v-model="migrationTask.name" placeholder="请输入任务名称"></el-input>
          </el-form-item>
          
          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="源数据源" required>
                <el-select 
                  v-model="migrationTask.source_id" 
                  placeholder="请选择源数据源"
                  style="width: 100%"
                  @change="onSourceChange"
                >
                  <el-option
                    v-for="source in dataSources"
                    :key="source.id"
                    :label="source.name"
                    :value="source.id"
                  >
                    <span style="float: left">{{ source.name }}</span>
                    <span style="float: right; color: #8492a6; font-size: 13px">{{ source.type }}</span>
                  </el-option>
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="目标数据源" required>
                <el-select 
                  v-model="migrationTask.target_id" 
                  placeholder="请选择目标数据源"
                  style="width: 100%"
                >
                  <el-option
                    v-for="target in dataSources"
                    :key="target.id"
                    :label="target.name"
                    :value="target.id"
                  >
                    <span style="float: left">{{ target.name }}</span>
                    <span style="float: right; color: #8492a6; font-size: 13px">{{ target.type }}</span>
                  </el-option>
                </el-select>
              </el-form-item>
            </el-col>
          </el-row>
          
          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="源表" required>
                <el-select 
                  v-model="migrationTask.source_table" 
                  placeholder="请选择源表"
                  style="width: 100%"
                  :disabled="!migrationTask.source_id"
                  @change="onTableChange"
                >
                  <el-option
                    v-for="table in sourceTables"
                    :key="table.name"
                    :label="`${table.name} (${table.rows}条)`"
                    :value="table.name"
                  />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="目标表">
                <el-input 
                  v-model="migrationTask.target_table" 
                  placeholder="留空则与源表同名"
                />
              </el-form-item>
            </el-col>
          </el-row>
          
          <el-form-item label="迁移类型">
            <el-checkbox v-model="migrationTask.migrate_structure">结构迁移</el-checkbox>
            <el-checkbox v-model="migrationTask.migrate_records">数据迁移</el-checkbox>
          </el-form-item>
          
          <el-divider content-position="left">
            <span style="font-weight: bold; color: #409EFF;">数据过滤 (WHERE条件)</span>
          </el-divider>
          
          <el-form-item label="过滤条件">
            <el-input
              v-model="migrationTask.filter_condition"
              type="textarea"
              :rows="2"
              placeholder="输入WHERE条件，例如: status = 'active' AND created_at > '2024-01-01'"
            />
            <div class="filter-tips">
              <el-text size="small" type="info">
                <el-icon><InfoFilled /></el-icon>
                留空则迁移所有数据。支持标准SQL WHERE语法。
              </el-text>
            </div>
          </el-form-item>
          
          <div class="filter-examples">
            <el-text size="small">常用示例：</el-text>
            <el-tag 
              v-for="(example, index) in filterExamples" 
              :key="index"
              class="example-tag"
              @click="applyFilterExample(example)"
              effect="plain"
            >
              {{ example.label }}
            </el-tag>
          </div>
          
          <el-divider content-position="left">
            <span style="font-weight: bold; color: #409EFF;">字段映射与转换</span>
          </el-divider>
          
          <el-form-item label="字段映射">
            <div class="mapping-container">
              <div v-if="fieldMappings.length === 0" class="no-mapping">
                <el-text type="info">尚未配置字段映射，将使用默认字段对应关系</el-text>
              </div>
              
              <div v-else class="mapping-table">
                <el-table :data="fieldMappings" border size="small">
                  <el-table-column label="序号" type="index" width="60" />
                  <el-table-column label="源字段" prop="source">
                    <template #default="{ row, $index }">
                      <el-select v-model="row.source" placeholder="选择源字段" clearable style="width: 100%">
                        <el-option
                          v-for="col in sourceSchema"
                          :key="col.column_name"
                          :label="`${col.column_name} (${col.data_type})`"
                          :value="col.column_name"
                        />
                      </el-select>
                    </template>
                  </el-table-column>
                  <el-table-column label="目标字段" prop="target">
                    <template #default="{ row, $index }">
                      <el-input v-model="row.target" placeholder="目标字段名" size="small" />
                    </template>
                  </el-table-column>
                  <el-table-column label="转换规则" prop="transform">
                    <template #default="{ row, $index }">
                      <el-select v-model="row.transform" placeholder="选择转换" clearable style="width: 100%" size="small">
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
              
              <el-button type="primary" size="small" @click="addFieldMapping" class="add-mapping-btn">
                <el-icon><Plus /></el-icon>
                添加字段映射
              </el-button>
            </div>
          </el-form-item>
          
          <div class="mapping-tips">
            <el-alert title="说明" type="info" :closable="false" show-icon>
              <template #default>
                <ul>
                  <li>• 不配置映射时，将自动使用源表字段名对应目标表字段</li>
                  <li>• 可以配置部分字段的映射，未配置的字段将使用默认对应关系</li>
                  <li>• 转换规则会在数据插入目标表前应用</li>
                </ul>
              </template>
            </el-alert>
          </div>
          
          <el-form-item>
            <el-button type="primary" @click="saveMigrationTask" :loading="saving">
              <el-icon><Document /></el-icon>
              {{ currentEditingTask ? '更新任务' : '创建任务' }}
            </el-button>
            <el-button @click="resetTask">
              <el-icon><Refresh /></el-icon>
              重置
            </el-button>
          </el-form-item>
        </el-form>
      </el-tab-pane>
      
      <el-tab-pane label="任务列表" name="list">
        <el-table :data="migrationHistory" style="width: 100%" border v-loading="loadingTasks">
          <el-table-column prop="name" label="任务名称" min-width="150" />
          <el-table-column prop="source_table" label="源表" min-width="100">
            <template #default="scope">
              <el-tag size="small">{{ scope.row.source_table || '-' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="过滤条件" min-width="150">
            <template #default="scope">
              <el-text size="small" :type="scope.row.filter_condition ? 'primary' : 'info'">
                {{ scope.row.filter_condition || '无过滤' }}
              </el-text>
            </template>
          </el-table-column>
          <el-table-column label="字段映射" min-width="100">
            <template #default="scope">
              <el-tag :type="scope.row.mapping_config ? 'warning' : 'info'" size="small">
                {{ scope.row.mapping_config ? '已配置' : '默认' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="100">
            <template #default="scope">
              <el-tag :type="getStatusType(scope.row.status)">
                {{ getStatusText(scope.row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="progress" label="进度" width="120">
            <template #default="scope">
              <el-progress 
                :percentage="scope.row.progress" 
                v-if="scope.row.status === 'running' || scope.row.status === 'completed'"
                :status="scope.row.status === 'completed' ? 'success' : ''"
              />
              <span v-else>-</span>
            </template>
          </el-table-column>
          <el-table-column label="数据量" width="120">
            <template #default="scope">
              <span v-if="scope.row.total_rows > 0">
                {{ scope.row.processed_rows || 0 }} / {{ scope.row.total_rows }}
              </span>
              <span v-else>-</span>
            </template>
          </el-table-column>
          <el-table-column prop="create_time" label="创建时间" width="160">
            <template #default="scope">
              {{ formatTime(scope.row.create_time) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="250" fixed="right">
            <template #default="scope">
              <el-button size="small" type="primary" @click="startMigration(scope.row)" 
                :disabled="scope.row.status === 'running' || scope.row.status === 'completed'">
                <el-icon><VideoPlay /></el-icon>
                开始
              </el-button>
              <el-button size="small" type="danger" @click="stopMigration(scope.row)" 
                :disabled="scope.row.status !== 'running'">
                <el-icon><VideoPause /></el-icon>
                停止
              </el-button>
              <el-button size="small" @click="viewLog(scope.row)">
                <el-icon><View /></el-icon>
                日志
              </el-button>
              <el-button size="small" type="danger" @click="deleteTask(scope.row)" 
                :disabled="scope.row.status === 'running'">
                <el-icon><Delete /></el-icon>
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>
    
    <el-dialog
      v-model="logDialogVisible"
      :title="`任务日志 - ${currentLogTask?.name || ''}`"
      width="800px"
      top="5vh"
    >
      <div class="log-content">
        <pre>{{ currentLogContent }}</pre>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, watch } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { 
  InfoFilled, Plus, Document, Refresh, VideoPlay, VideoPause, View, Delete 
} from '@element-plus/icons-vue';
import { 
  getDataSourceList, 
  createMigrationTask, 
  getMigrationTaskList, 
  getMigrationTaskById, 
  updateMigrationTask, 
  startMigrationTask, 
  stopMigrationTask, 
  deleteMigrationTask,
  getDataSourceTables,
  getTableSchema
} from '../api';

const activeTab = ref('create');
const saving = ref(false);
const loadingTasks = ref(false);

const migrationTask = reactive({
  id: null,
  name: '',
  source_id: null,
  target_id: null,
  source_table: '',
  target_table: '',
  migrate_structure: true,
  migrate_records: true,
  filter_condition: '',
  mapping_config: ''
});

const dataSources = ref([]);
const sourceTables = ref([]);
const sourceSchema = ref([]);
const fieldMappings = ref([]);
const migrationHistory = ref([]);
const currentEditingTask = ref(null);

const logDialogVisible = ref(false);
const currentLogTask = ref(null);
const currentLogContent = ref('');

const filterExamples = [
  { label: "状态为active", value: "status = 'active'" },
  { label: "ID大于100", value: "id > 100" },
  { label: "日期范围内", value: "created_at BETWEEN '2024-01-01' AND '2024-12-31'" },
  { label: "名称包含test", value: "name LIKE '%test%'" }
];

const loadDataSourceList = async () => {
  try {
    const response = await getDataSourceList();
    dataSources.value = response.data;
  } catch (error) {
    console.error('加载数据源列表失败:', error);
    ElMessage.error('加载数据源列表失败：' + error.message);
  }
};

const loadMigrationTaskList = async () => {
  loadingTasks.value = true;
  try {
    const response = await getMigrationTaskList();
    migrationHistory.value = response.data;
  } catch (error) {
    console.error('加载迁移任务列表失败:', error);
    ElMessage.error('加载迁移任务列表失败：' + error.message);
  } finally {
    loadingTasks.value = false;
  }
};

const onSourceChange = async (sourceId) => {
  migrationTask.source_table = '';
  sourceTables.value = [];
  sourceSchema.value = [];
  fieldMappings.value = [];
  
  if (!sourceId) return;
  
  try {
    const response = await getDataSourceTables(sourceId);
    sourceTables.value = response.data;
    ElMessage.success(`成功加载 ${sourceTables.value.length} 个表`);
  } catch (error) {
    console.error('加载表列表失败:', error);
    ElMessage.error('加载表列表失败：' + (error.response?.data?.detail || error.message));
  }
};

const onTableChange = async (tableName) => {
  sourceSchema.value = [];
  fieldMappings.value = [];
  
  if (!tableName || !migrationTask.source_id) return;
  
  try {
    const response = await getTableSchema(migrationTask.source_id, tableName);
    sourceSchema.value = response.data;
    ElMessage.success(`成功加载 ${sourceSchema.value.length} 个字段`);
  } catch (error) {
    console.error('加载表结构失败:', error);
    ElMessage.error('加载表结构失败：' + (error.response?.data?.detail || error.message));
  }
};

const applyFilterExample = (example) => {
  migrationTask.filter_condition = example.value;
  ElMessage.info(`已应用: ${example.label}`);
};

const addFieldMapping = () => {
  fieldMappings.value.push({
    source: '',
    target: '',
    transform: ''
  });
};

const removeFieldMapping = (index) => {
  fieldMappings.value.splice(index, 1);
};

const buildMappingConfig = () => {
  const validMappings = fieldMappings.value.filter(m => m.source && m.target);
  if (validMappings.length === 0) {
    return null;
  }
  
  return {
    mappings: validMappings.map(m => ({
      source: m.source,
      target: m.target,
      transform: m.transform || undefined
    })).filter(m => m)
  };
};

const saveMigrationTask = async () => {
  if (!migrationTask.name) {
    ElMessage.warning('请输入任务名称');
    return;
  }
  if (!migrationTask.source_id || !migrationTask.target_id) {
    ElMessage.warning('请选择源数据源和目标数据源');
    return;
  }
  if (migrationTask.source_id === migrationTask.target_id) {
    ElMessage.warning('源数据源和目标数据源不能相同');
    return;
  }
  if (!migrationTask.source_table) {
    ElMessage.warning('请选择源表');
    return;
  }
  
  saving.value = true;
  
  try {
    const mappingConfig = buildMappingConfig();
    
    const taskData = {
      name: migrationTask.name,
      source_id: migrationTask.source_id,
      target_id: migrationTask.target_id,
      source_table: migrationTask.source_table,
      target_table: migrationTask.target_table || migrationTask.source_table,
      migrate_structure: migrationTask.migrate_structure,
      migrate_records: migrationTask.migrate_records,
      filter_condition: migrationTask.filter_condition || null,
      mapping_config: mappingConfig ? JSON.stringify(mappingConfig) : null
    };
    
    if (migrationTask.id) {
      await updateMigrationTask(migrationTask.id, taskData);
      ElMessage.success('任务更新成功！');
    } else {
      await createMigrationTask(taskData);
      ElMessage.success('任务创建成功！');
    }
    
    resetTask();
    loadMigrationTaskList();
    activeTab.value = 'list';
    
  } catch (error) {
    console.error('保存任务失败:', error);
    ElMessage.error('保存任务失败：' + (error.response?.data?.detail || error.message));
  } finally {
    saving.value = false;
  }
};

const startMigration = async (task) => {
  try {
    const response = await startMigrationTask(task.id);
    ElMessage.success('迁移任务已启动！');
    
    const index = migrationHistory.value.findIndex(t => t.id === task.id);
    if (index !== -1) {
      migrationHistory.value[index].status = 'running';
      migrationHistory.value[index].progress = 0;
    }
    
    pollTaskStatus(task.id);
    
  } catch (error) {
    console.error('启动任务失败:', error);
    ElMessage.error('启动任务失败：' + (error.response?.data?.detail || error.message));
  }
};

const stopMigration = async (task) => {
  try {
    await ElMessageBox.confirm(
      '确定要停止正在运行的迁移任务吗？',
      '提示',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    );
    
    await stopMigrationTask(task.id);
    
    const index = migrationHistory.value.findIndex(t => t.id === task.id);
    if (index !== -1) {
      migrationHistory.value[index].status = 'cancelled';
    }
    
    ElMessage.success('迁移任务已停止！');
    
  } catch (error) {
    if (error !== 'cancel') {
      console.error('停止任务失败:', error);
      ElMessage.error('停止任务失败：' + (error.response?.data?.detail || error.message));
    }
  }
};

const pollTaskStatus = (taskId) => {
  const poll = async () => {
    try {
      const response = await getMigrationTaskById(taskId);
      const task = response.data;
      
      const index = migrationHistory.value.findIndex(t => t.id === taskId);
      if (index !== -1) {
        migrationHistory.value[index] = { ...migrationHistory.value[index], ...task };
      }
      
      if (task.status === 'running') {
        setTimeout(poll, 2000);
      } else if (task.status === 'completed') {
        ElMessage.success('迁移任务完成！');
      } else if (task.status === 'failed') {
        ElMessage.error('迁移任务失败');
      }
      
    } catch (error) {
      console.error('获取任务状态失败:', error);
    }
  };
  
  poll();
};

const viewLog = async (task) => {
  try {
    const response = await getMigrationTaskById(task.id);
    const taskWithLog = response.data;
    
    currentLogTask.value = task;
    currentLogContent.value = taskWithLog.log || '暂无日志信息';
    logDialogVisible.value = true;
    
  } catch (error) {
    console.error('查看日志失败:', error);
    ElMessage.error('查看日志失败：' + error.message);
  }
};

const resetTask = () => {
  Object.assign(migrationTask, {
    id: null,
    name: '',
    source_id: null,
    target_id: null,
    source_table: '',
    target_table: '',
    migrate_structure: true,
    migrate_records: true,
    filter_condition: '',
    mapping_config: ''
  });
  sourceTables.value = [];
  sourceSchema.value = [];
  fieldMappings.value = [];
  currentEditingTask.value = null;
};

const deleteTask = async (task) => {
  try {
    await ElMessageBox.confirm(
      '此操作将永久删除该任务, 是否继续?',
      '提示',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    );
    
    await deleteMigrationTask(task.id);
    ElMessage.success('任务删除成功！');
    loadMigrationTaskList();
    
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除任务失败:', error);
      ElMessage.error('删除任务失败：' + (error.response?.data?.detail || error.message));
    }
  }
};

const getStatusType = (status) => {
  switch (status) {
    case 'completed': return 'success';
    case 'running': return 'warning';
    case 'failed': return 'danger';
    case 'cancelled': return 'info';
    default: return '';
  }
};

const getStatusText = (status) => {
  switch (status) {
    case 'pending': return '待执行';
    case 'running': return '运行中';
    case 'completed': return '已完成';
    case 'failed': return '失败';
    case 'cancelled': return '已取消';
    default: return status;
  }
};

const formatTime = (time) => {
  if (!time) return '-';
  return new Date(time).toLocaleString();
};

onMounted(() => {
  loadDataSourceList();
  loadMigrationTaskList();
});

watch(activeTab, (newTab) => {
  if (newTab === 'list') {
    loadMigrationTaskList();
  }
});
</script>

<style scoped>
.migration-task {
  width: 100%;
  padding: 20px;
  background-color: #fff;
  border-radius: 8px;
}

.form {
  max-width: 1000px;
}

.filter-tips {
  margin-top: 8px;
}

.filter-examples {
  margin-bottom: 20px;
}

.example-tag {
  margin: 5px 8px 5px 0;
  cursor: pointer;
  transition: all 0.3s;
}

.example-tag:hover {
  transform: scale(1.05);
}

.mapping-container {
  width: 100%;
}

.no-mapping {
  padding: 20px;
  text-align: center;
  background-color: #f5f7fa;
  border-radius: 4px;
}

.mapping-table {
  margin-bottom: 15px;
}

.add-mapping-btn {
  margin-top: 10px;
}

.mapping-tips {
  margin: 20px 0;
}

.mapping-tips ul {
  margin: 0;
  padding-left: 20px;
}

.mapping-tips li {
  margin: 5px 0;
  color: #606266;
}

.log-content {
  max-height: 600px;
  overflow-y: auto;
  background-color: #f5f7fa;
  padding: 15px;
  border-radius: 4px;
}

.log-content pre {
  white-space: pre-wrap;
  word-wrap: break-word;
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  color: #303133;
}
</style>
