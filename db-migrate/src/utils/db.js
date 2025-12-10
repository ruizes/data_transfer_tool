import mysql from 'mysql2/promise'
import sql from 'mssql'

// MySQL 连接工具
export class MySQLClient {
  constructor(config) {
    this.config = {
      host: config.host,
      port: config.port || 3306,
      user: config.username,
      password: config.password,
      database: config.database,
      connectTimeout: 10000
    }
    this.connection = null
  }

  async connect() {
    try {
      this.connection = await mysql.createConnection(this.config)
      return { success: true, message: '连接成功' }
    } catch (error) {
      return { success: false, message: error.message }
    }
  }

  async getTables() {
    if (!this.connection) {
      await this.connect()
    }
    const [rows] = await this.connection.execute('SHOW TABLES')
    return rows.map(row => row[Object.keys(row)[0]])
  }

  async getTableSchema(tableName) {
    if (!this.connection) {
      await this.connect()
    }
    const [rows] = await this.connection.execute(`DESCRIBE ${tableName}`)
    return rows
  }

  async getTableData(tableName, page = 1, pageSize = 1000) {
    if (!this.connection) {
      await this.connect()
    }
    const offset = (page - 1) * pageSize
    const [rows] = await this.connection.execute(`SELECT * FROM ${tableName} LIMIT ? OFFSET ?`, [pageSize, offset])
    return rows
  }

  async getTotalCount(tableName) {
    if (!this.connection) {
      await this.connect()
    }
    const [rows] = await this.connection.execute(`SELECT COUNT(*) as count FROM ${tableName}`)
    return rows[0].count
  }

  async executeSQL(sql) {
    if (!this.connection) {
      await this.connect()
    }
    return await this.connection.execute(sql)
  }

  async close() {
    if (this.connection) {
      await this.connection.end()
    }
  }
}

// SQL Server 连接工具
export class SQLServerClient {
  constructor(config) {
    this.config = {
      user: config.username,
      password: config.password,
      server: config.host,
      port: config.port || 1433,
      database: config.database,
      options: {
        encrypt: false,
        connectTimeout: 10000
      }
    }
    this.pool = null
  }

  async connect() {
    try {
      this.pool = await sql.connect(this.config)
      return { success: true, message: '连接成功' }
    } catch (error) {
      return { success: false, message: error.message }
    }
  }

  async getTables() {
    if (!this.pool) {
      await this.connect()
    }
    const result = await this.pool.request()
      .query("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'BASE TABLE'")
    return result.recordset.map(row => row.TABLE_NAME)
  }

  async getTableSchema(tableName) {
    if (!this.pool) {
      await this.connect()
    }
    const result = await this.pool.request()
      .query(`SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, COLUMN_DEFAULT FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = '${tableName}'`)
    return result.recordset
  }

  async getTableData(tableName, page = 1, pageSize = 1000) {
    if (!this.pool) {
      await this.connect()
    }
    const offset = (page - 1) * pageSize
    const result = await this.pool.request()
      .query(`SELECT * FROM ${tableName} ORDER BY (SELECT NULL) OFFSET ${offset} ROWS FETCH NEXT ${pageSize} ROWS ONLY`)
    return result.recordset
  }

  async getTotalCount(tableName) {
    if (!this.pool) {
      await this.connect()
    }
    const result = await this.pool.request()
      .query(`SELECT COUNT(*) as count FROM ${tableName}`)
    return result.recordset[0].count
  }

  async executeSQL(sql) {
    if (!this.pool) {
      await this.connect()
    }
    return await this.pool.request().query(sql)
  }

  async close() {
    await sql.close()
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
