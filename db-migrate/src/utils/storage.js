// 数据源存储管理
const STORAGE_KEY = 'db_migrate_datasources'

export function saveDatasources(datasources) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(datasources))
}

export function getDatasources() {
  const data = localStorage.getItem(STORAGE_KEY)
  return data ? JSON.parse(data) : []
}

export function addDatasource(datasource) {
  const datasources = getDatasources()
  datasources.push({ ...datasource, id: Date.now() })
  saveDatasources(datasources)
  return datasources
}

export function deleteDatasource(id) {
  const datasources = getDatasources()
  const filtered = datasources.filter(item => item.id !== id)
  saveDatasources(filtered)
  return filtered
}
