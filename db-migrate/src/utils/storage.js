const STORAGE_KEY = 'db_migrate_datasources'

// 保存数据源列表
export function saveDatasources(datasources) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(datasources))
}

// 获取数据源列表
export function getDatasources() {
  const data = localStorage.getItem(STORAGE_KEY)
  return data ? JSON.parse(data) : []
}

// 添加数据源
export function addDatasource(datasource) {
  const datasources = getDatasources()
  datasources.push({
    ...datasource,
    id: Date.now(),
    createTime: new Date().toLocaleString()
  })
  saveDatasources(datasources)
}

// 删除数据源
export function deleteDatasource(id) {
  const datasources = getDatasources()
  const filtered = datasources.filter(item => item.id !== id)
  saveDatasources(filtered)
}

// 更新数据源
export function updateDatasource(id, datasource) {
  const datasources = getDatasources()
  const index = datasources.findIndex(item => item.id === id)
  if (index !== -1) {
    datasources[index] = { ...datasources[index], ...datasource }
    saveDatasources(datasources)
  }
}