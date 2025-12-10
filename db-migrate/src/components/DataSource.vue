<template>
  <div class="datasource-container">
    <el-card class="config-card">
      <template #header>
        <span>添加数据源</span>
      </template>
      <el-form :model="form" label-width="100px">
        <el-form-item label="数据源名称">
          <el-input v-model="form.name" placeholder="请输入数据源名称" />
        </el-form-item>
        <el-form-item label="数据库类型">
          <el-select v-model="form.type" placeholder="请选择数据库类型">
            <el-option label="MySQL" value="mysql" />
            <el-option label="SQL Server" value="sqlserver" />
          </el-select>
        </el-form-item>
        <el-form-item label="主机地址">
          <el-input v-model="form.host" placeholder="请输入主机地址" />
        </el-form-item>
        <el-form-item label="端口">
          <el-input v-model.number="form.port" :placeholder="form.type === 'mysql' ? '3306' : '1433'" />
        </el-form-item>
        <el-form-item label="用户名">
          <el-input v-model="form.username" placeholder="请输入用户名" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="form.password" type="password" placeholder="请输入密码" />
        </el-form-item>
        <el-form-item label="数据库名">
          <el-input v-model="form.database" placeholder="请输入数据库名" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="testConnection" :loading="testing">测试连接</el-button>
          <el-button type="success" @click="saveDatasource" :disabled="!isFormValid">保存</el-button>
          <el-button @click="resetForm">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="list-card" style="margin-top: 20px;">
      <template #header>
        <span>数据源列表</span>
      </template>
      <el-table :data="datasources" border stripe>
        <el-table-column prop="name" label="数据源名称" />
        <el-table-column prop="type" label="数据库类型">
          <template #default="scope">
            <el-tag :type="scope.row.type === 'mysql' ? 'primary' : 'success'">
              {{ scope.row.type === 'mysql' ? 'MySQL' : 'SQL Server' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="host" label="主机地址" />
        <el-table-column prop="database" label="数据库名" />
        <el-table-column label="操作" width="200">
          <template #default="scope">
            <el-button size="small" @click="testConnection(scope.row)">测试连接</el-button>
            <el-button size="small" type="danger" @click="deleteDatasource(scope.row.id)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getDBClient } from '../utils/db'
import { getDatasources, addDatasource, deleteDatasource as deleteDS } from '../utils/storage'

const emit = defineEmits(['datasource-updated'])

const form = ref({
  name: '',
  type: 'mysql',
  host: 'localhost',
  port: 3306,
  username: 'root',
  password: '',
  database: ''
})

const datasources = ref([])
const testing = ref(false)

onMounted(() => {
  datasources.value = getDatasources()
})

const isFormValid = computed(() => {
  return form.value.name && form.value.host && form.value.port && form.value.username && form.value.database
})

const testConnection = async (datasource = form.value) => {
  testing.value = true
  try {
    const client = getDBClient(datasource)
    const result = await client.connect()
    if (result.success) {
      ElMessage.success('连接成功！')
      await client.close()
    } else {
      ElMessage.error(`连接失败：${result.message}`)
    }
  } catch (error) {
    ElMessage.error(`连接失败：${error.message}`)
  } finally {
    testing.value = false
  }
}

const saveDatasource = () => {
  if (!isFormValid.value) {
    ElMessage.warning('请填写完整表单信息')
    return
  }
  datasources.value = addDatasource(form.value)
  emit('datasource-updated', datasources.value)
  ElMessage.success('数据源保存成功')
  resetForm()
}

const deleteDatasource = (id) => {
  datasources.value = deleteDS(id)
  emit('datasource-updated', datasources.value)
  ElMessage.success('数据源删除成功')
}

const resetForm = () => {
  form.value = {
    name: '',
    type: 'mysql',
    host: 'localhost',
    port: 3306,
    username: 'root',
    password: '',
    database: ''
  }
}

watch(() => form.value.type, (newType) => {
  form.value.port = newType === 'mysql' ? 3306 : 1433
})
</script>

<style scoped>
.datasource-container {
  max-width: 1200px;
  margin: 0 auto;
}

.config-card {
  max-width: 600px;
}

.list-card {
  max-width: 100%;
}
</style>
