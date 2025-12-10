import mysql from 'mysql2/promise'
import sql from 'mssql'

// MySQL客户端
class MySQLClient {
  constructor(config) {
    this.config = config
    this.connection = null
  }

  async connect() {
    try {
      this.connection = await mysql.createConnection({
        host: this.config.host,
        port: this.config.port,
        user: this.config.username,
        password: this.config.password,
        database: this.config.database
      })
      return { success: true, message: '连接成功' }
    } catch (error) {
      return { success: false, message: error.message }
    }
  }

  async disconnect() {
    if (this.connection) {
      await this.connection.end()
    }
  }

  async getTables() {
    try {
      const [rows] = await this.connection.execute(
        'SELECT table_name FROM information_schema.tables WHERE table_schema = ?',
        [this.config.database]
      )
      return rows.map(row => row.table_name)
    } catch (error) {
      throw new Error(`获取表列表失败: ${error.message}`)
    }
  }

  async getTableSchema(tableName) {
    try {
      const [rows] = await this.connection.execute(
        'DESCRIBE ??',
        [tableName]
      )
      return rows
    } catch (error) {
      throw new Error(`获取表结构失败: ${error.message}`)
    }
  }

  async getTableData(tableName, page = 1, pageSize = 1000) {
    try {
      const offset = (page - 1) * pageSize
      const [rows] = await this.connection.execute(
        'SELECT * FROM ?? LIMIT ? OFFSET ?',
        [tableName, pageSize, offset]
      )
      return rows
    } catch (error) {
      throw new Error(`获取表数据失败: ${error.message}`)
    }
  }

  async countTableData(tableName) {
    try {
      const [rows] = await this.connection.execute(
        'SELECT COUNT(*) as count FROM ??',
        [tableName]
      )
      return rows[0].count
    } catch (error) {
      throw new Error(`统计数据失败: ${error.message}`)
    }
  }
}

// SQL Server客户端
class SQLServerClient {
  constructor(config) {
    this.config = config
    this.connection = null
  }

  async connect() {
    try {
      this.connection = await sql.connect({
        server: this.config.host,
        port: this.config.port,
        user: this.config.username,
        password: this.config.password,
        database: this.config.database,
        options: {
          encrypt: false
        }
      })
      return { success: true, message: '连接成功' }
    } catch (error) {
      return { success: false, message: error.message }
    }
  }

  async disconnect() {
    await sql.close()
  }

  async getTables() {
    try {
      const result = await this.connection.query(
        `SELECT table_name FROM information_schema.tables WHERE table_catalog = '${this.config.database}'`
      )
      return result.recordset.map(row => row.table_name)
    } catch (error) {
      throw new Error(`获取表列表失败: ${error.message}`)
    }
  }

  async getTableSchema(tableName) {
    try {
      const result = await this.connection.query(
        `SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, COLUMN_DEFAULT FROM information_schema.columns WHERE table_name = '${tableName}' AND table_catalog = '${this.config.database}'`
      )
      return result.recordset
    } catch (error) {
      throw new Error(`获取表结构失败: ${error.message}`)
    }
  }

  async getTableData(tableName, page = 1, pageSize = 1000) {
    try {
      const offset = (page - 1) * pageSize
      const result = await this.connection.query(
        `SELECT * FROM ${tableName} ORDER BY (SELECT NULL) OFFSET ${offset} ROWS FETCH NEXT ${pageSize} ROWS ONLY`
      )
      return result.recordset
    } catch (error) {
      throw new Error(`获取表数据失败: ${error.message}`)
    }
  }

  async countTableData(tableName) {
    try {
      const result = await this.connection.query(
        `SELECT COUNT(*) as count FROM ${tableName}`
      )
      return result.recordset[0].count
    } catch (error) {
      throw new Error(`统计数据失败: ${error.message}`)
    }
  }
}

export function getDBClient(config) {
  if (config.type === 'mysql') {
    return new MySQLClient(config)
  } else if (config.type === 'sqlserver') {
    return new SQLServerClient(config)
  }
  throw new Error('不支持的数据库类型')
}