<template>
  <div class="datasource-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>数据源管理</span>
          <el-button type="primary" size="small" @click="showAddDialog = true">
            <el-icon><Plus /></el-icon>
            添加数据源
          </el-button>
        </div>
      </template>

      <el-table :data="datasources" border stripe>
        <el-table-column prop="name" label="数据源名称" />
        <el-table-column prop="type" label="数据库类型">
          <template #default="scope">
            <el-tag :type="scope.row.type === 'mysql' ? 'success' : 'primary'">
              {{ scope.row.type === 'mysql' ? 'MySQL' : 'SQL Server' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="host" label="地址" />
        <el-table-column prop="database" label="数据库" />
        <el-table-column prop="username" label="用户名" />
        <el-table-column prop="createTime" label="创建时间" />
        <el-table-column label="操作" width="200">
          <template #default="scope">
            <el-button size="small" @click="testConnection(scope.row)">
              测试连接
            </el-button>
            <el-button size="small" type="danger" @click="deleteDatasource(scope.row.id)">
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 添加数据源对话框 -->
    <el-dialog v-model="showAddDialog" title="添加数据源" width="500px">
      <el-form :model="formData" :rules="formRules" ref="formRef" label-width="100px">
        <el-form-item label="数据源名称" prop="name">
          <el-input v-model="formData.name" placeholder="请输入数据源名称" />
        </el-form-item>
        <el-form-item label="数据库类型" prop="type">
          <el-select v-model="formData.type" placeholder="请选择数据库类型">
            <el-option label="MySQL" value="mysql" />
            <el-option label="SQL Server" value="sqlserver" />
          </el-select>
        </el-form-item>
        <el-form-item label="主机地址" prop="host">
          <el-input v-model="formData.host" placeholder="请输入主机地址" />
        </el-form-item>
        <el-form-item label="端口" prop="port">
          <el-input-number v-model="formData.port" :min="1" :max="65535" style="width: 100%" />
        </el-form-item>
        <el-form-item label="数据库名" prop="database">
          <el-input v-model="formData.database" placeholder="请输入数据库名" />
        </el-form-item>
        <el-form-item label="用户名" prop="username">
          <el-input v-model="formData.username" placeholder="请输入用户名" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="formData.password" type="password" placeholder="请输入密码" />
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="showAddDialog = false">取消</el-button>
          <el-button type="primary" @click="saveDatasource">保存</el-button>
        </span>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { getDatasources, addDatasource, deleteDatasource } from '../utils/storage'
import { getDBClient } from '../utils/db'

const datasources = ref([])
const showAddDialog = ref(false)
const formRef = ref(null)

const formData = ref({
  name: '',
  type: 'mysql',
  host: 'localhost',
  port: 3306,
  database: '',
  username: 'root',
  password: ''
})

const formRules = ref({
  name: [{ required: true, message: '请输入数据源名称', trigger: 'blur' }],
  type: [{ required: true, message: '请选择数据库类型', trigger: 'change' }],
  host: [{ required: true, message: '请输入主机地址', trigger: 'blur' }],
  port: [{ required: true, message: '请输入端口', trigger: 'blur' }],
  database: [{ required: true, message: '请输入数据库名', trigger: 'blur' }],
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }]
})

onMounted(() => {
  loadDatasources()
})

function loadDatasources() {
  datasources.value = getDatasources()
}

function saveDatasource() {
  formRef.value.validate((valid) => {
    if (valid) {
      addDatasource(formData.value)
      showAddDialog.value = false
      ElMessage.success('数据源添加成功')
      loadDatasources()
      // 重置表单
      formData.value = {
        name: '',
        type: 'mysql',
        host: 'localhost',
        port: 3306,
        database: '',
        username: 'root',
        password: ''
      }
    }
  })
}

async function testConnection(datasource) {
  try {
    const client = getDBClient(datasource)
    const result = await client.connect()
    if (result.success) {
      ElMessage.success('连接成功')
      await client.disconnect()
    } else {
      ElMessage.error(`连接失败: ${result.message}`)
    }
  } catch (error) {
    ElMessage.error(`连接失败: ${error.message}`)
  }
}

async function deleteDatasource(id) {
  try {
    await ElMessageBox.confirm(
      '此操作将永久删除该数据源, 是否继续?',
      '提示',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
    deleteDatasource(id)
    loadDatasources()
    ElMessage.success('删除成功')
  } catch {
    ElMessage.info('已取消删除')
  }
}
</script>

<style scoped>
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.datasource-container {
  padding: 20px;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
}
</style>