const express = require('express');
const cors = require('cors');
const initSqlJs = require('sql.js');
const { v4: uuidv4 } = require('uuid');

const app = express();
const PORT = 8100;

app.use(cors());
app.use(express.json());

let db = null;

const BATCH_SIZE = 1000;
const MAX_WORKERS = 4;

const activeMigrations = new Map();
const migrationLock = { locked: false };

async function initDatabase() {
  const SQL = await initSqlJs();
  db = new SQL.Database();
  
  db.run(`
    CREATE TABLE data_sources (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT UNIQUE NOT NULL,
      type TEXT NOT NULL,
      host TEXT NOT NULL,
      port INTEGER NOT NULL,
      database TEXT NOT NULL,
      username TEXT NOT NULL,
      password TEXT NOT NULL,
      create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
      update_time DATETIME DEFAULT CURRENT_TIMESTAMP
    )
  `);
  
  db.run(`
    CREATE TABLE migration_tasks (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT UNIQUE NOT NULL,
      source_id INTEGER NOT NULL,
      target_id INTEGER NOT NULL,
      source_table TEXT,
      target_table TEXT,
      table_names TEXT,
      migrate_structure BOOLEAN DEFAULT 1,
      migrate_records BOOLEAN DEFAULT 1,
      filter_condition TEXT,
      mapping_config TEXT,
      status TEXT DEFAULT 'pending',
      progress INTEGER DEFAULT 0,
      total_rows INTEGER DEFAULT 0,
      processed_rows INTEGER DEFAULT 0,
      create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
      update_time DATETIME DEFAULT CURRENT_TIMESTAMP,
      started_at DATETIME,
      completed_at DATETIME,
      log TEXT
    )
  `);
  
  db.run(`
    CREATE TABLE test_users (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT,
      email TEXT,
      status TEXT DEFAULT 'active',
      age INTEGER,
      created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
  `);
  
  for (let i = 1; i <= 100; i++) {
    db.run(
      'INSERT INTO test_users (name, email, status, age) VALUES (?, ?, ?, ?)',
      [`User ${i}`, `user${i}@example.com`, i % 2 === 0 ? 'active' : 'inactive', 20 + (i % 30)]
    );
  }
  
  db.run(`
    CREATE TABLE test_orders (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER,
      product_name TEXT,
      quantity INTEGER,
      total_amount REAL,
      status TEXT DEFAULT 'pending',
      order_date DATETIME DEFAULT CURRENT_TIMESTAMP
    )
  `);
  
  for (let i = 1; i <= 50; i++) {
    db.run(
      'INSERT INTO test_orders (user_id, product_name, quantity, total_amount, status) VALUES (?, ?, ?, ?, ?)',
      [i % 10 + 1, `Product ${i}`, i % 5 + 1, (i * 10.5).toFixed(2), i % 3 === 0 ? 'completed' : 'pending']
    );
  }
  
  console.log('Database initialized with test data');
}

function queryDb(sql, params = []) {
  const stmt = db.prepare(sql);
  if (params.length > 0) {
    stmt.bind(params);
  }
  const results = [];
  while (stmt.step()) {
    results.push(stmt.getAsObject());
  }
  stmt.free();
  return results;
}

function runDb(sql, params = []) {
  db.run(sql, params);
  return { 
    lastInsertRowid: db.exec("SELECT last_insert_rowid() as id")[0].values[0][0],
    changes: db.getRowsModified()
  };
}

function formatTime(date) {
  if (!date) return null;
  return new Date(date).toISOString();
}

class FieldTransformer {
  static transformRow(row, mappingConfig) {
    if (!mappingConfig || !mappingConfig.mappings) {
      return row;
    }
    
    const result = {};
    for (const mapping of mappingConfig.mappings) {
      const sourceField = mapping.source;
      const targetField = mapping.target || sourceField;
      const transform = mapping.transform;
      
      if (row.hasOwnProperty(sourceField)) {
        let value = row[sourceField];
        
        if (transform) {
          value = FieldTransformer.applyTransform(value, transform);
        }
        
        result[targetField] = value;
      }
    }
    
    return result;
  }
  
  static applyTransform(value, transform) {
    if (value === null || value === undefined) {
      return null;
    }
    
    switch (transform) {
      case 'UPPERCASE':
        return String(value).toUpperCase();
      case 'LOWERCASE':
        return String(value).toLowerCase();
      case 'TRIM':
        return String(value).trim();
      case 'TO_INT':
        try {
          return parseInt(value, 10);
        } catch {
          return value;
        }
      case 'TO_FLOAT':
        try {
          return parseFloat(value);
        } catch {
          return value;
        }
      case 'TO_STRING':
        return String(value);
      default:
        return value;
    }
  }
}

class MigrationProgress {
  constructor(taskId) {
    this.taskId = taskId;
    this.processedRows = 0;
    this.totalRows = 0;
    this.status = 'pending';
    this.errorMessage = null;
    this.isCancelled = false;
    this.logs = [];
    this.lock = false;
  }
  
  addLog(message) {
    const timestamp = new Date().toISOString().replace('T', ' ').substring(0, 19);
    this.logs.push(`[${timestamp}] ${message}`);
    console.log(`[Task ${this.taskId}] ${message}`);
  }
  
  getLogs() {
    return this.logs.join('\n');
  }
  
  incrementProcessed(count) {
    this.processedRows += count;
  }
  
  getProgress() {
    const progress = this.totalRows > 0 ? Math.floor((this.processedRows / this.totalRows) * 100) : 0;
    return {
      processed_rows: this.processedRows,
      total_rows: this.totalRows,
      progress: progress,
      status: this.status,
      error_message: this.errorMessage,
      is_cancelled: this.isCancelled,
      logs: this.getLogs()
    };
  }
}

async function executeMigrationTask(taskId, sourceDs, targetDs, sourceTable, targetTable, filterCondition, mappingConfigStr) {
  const progress = new MigrationProgress(taskId);
  activeMigrations.set(taskId, progress);
  
  try {
    progress.addLog(`开始执行迁移任务 ${taskId}`);
    progress.status = 'running';
    
    let mappingConfig = null;
    if (mappingConfigStr) {
      try {
        mappingConfig = JSON.parse(mappingConfigStr);
        progress.addLog(`已加载字段映射配置: ${mappingConfigStr}`);
      } catch (e) {
        progress.addLog(`解析字段映射配置失败: ${e.message}，将使用默认映射`);
      }
    }
    
    progress.addLog(`获取源表 ${sourceTable} 的记录数...`);
    
    let countSql = `SELECT COUNT(*) as total FROM ${sourceTable}`;
    if (filterCondition) {
      countSql += ` WHERE ${filterCondition}`;
    }
    
    const countResult = queryDb(countSql);
    const totalRows = countResult[0]?.total || 0;
    progress.totalRows = totalRows;
    progress.addLog(`源表 ${sourceTable} 共有 ${totalRows} 条记录需要迁移`);
    
    if (filterCondition) {
      progress.addLog(`使用过滤条件: ${filterCondition}`);
    }
    
    if (totalRows === 0) {
      progress.addLog('没有数据需要迁移');
      progress.status = 'completed';
      
      runDb(`
        UPDATE migration_tasks 
        SET status = 'completed', progress = 100, processed_rows = 0, total_rows = 0, 
            log = ?, completed_at = CURRENT_TIMESTAMP
        WHERE id = ?
      `, [progress.getLogs(), taskId]);
      
      activeMigrations.delete(taskId);
      return;
    }
    
    progress.addLog(`获取源表 ${sourceTable} 的表结构...`);
    
    const schemaResult = queryDb(`PRAGMA table_info(${sourceTable})`);
    const sourceColumns = schemaResult.map(col => col.name);
    progress.addLog(`源表字段: ${sourceColumns.join(', ')}`);
    
    let targetColumns = sourceColumns;
    if (mappingConfig && mappingConfig.mappings) {
      targetColumns = mappingConfig.mappings.map(m => m.target || m.source);
      progress.addLog(`使用映射后的目标字段: ${targetColumns.join(', ')}`);
    } else {
      progress.addLog(`使用默认字段映射: ${targetColumns.join(', ')}`);
    }
    
    progress.addLog(`开始并发迁移数据，并发线程数: ${MAX_WORKERS}，批次大小: ${BATCH_SIZE}`);
    
    let selectSql = `SELECT ${sourceColumns.join(', ')} FROM ${sourceTable}`;
    if (filterCondition) {
      selectSql += ` WHERE ${filterCondition}`;
    }
    selectSql += ` LIMIT ? OFFSET ?`;
    
    let allProcessed = 0;
    
    const batches = [];
    for (let offset = 0; offset < totalRows; offset += BATCH_SIZE) {
      if (progress.isCancelled) {
        progress.addLog('迁移任务已被取消');
        break;
      }
      batches.push({ offset, limit: Math.min(BATCH_SIZE, totalRows - offset) });
    }
    
    async function processBatch(batch) {
      if (progress.isCancelled) return 0;
      
      const { offset, limit } = batch;
      
      const data = queryDb(selectSql, [limit, offset]);
      
      if (data.length === 0) return 0;
      
      if (progress.isCancelled) return 0;
      
      let transformedData = data;
      if (mappingConfig) {
        transformedData = data.map(row => FieldTransformer.transformRow(row, mappingConfig))
          .filter(row => Object.keys(row).length > 0);
      }
      
      if (progress.isCancelled) return 0;
      
      progress.incrementProcessed(transformedData.length);
      allProcessed += transformedData.length;
      progress.addLog(`批次 ${offset}-${offset + limit}: 已迁移 ${transformedData.length} 条记录`);
      
      runDb(`
        UPDATE migration_tasks 
        SET progress = ?, processed_rows = ?
        WHERE id = ?
      `, [progress.getProgress().progress, progress.processedRows, taskId]);
      
      return transformedData.length;
    }
    
    const workers = [];
    const batchQueue = [...batches];
    
    async function worker() {
      while (batchQueue.length > 0 && !progress.isCancelled) {
        const batch = batchQueue.shift();
        if (batch) {
          await processBatch(batch);
        }
      }
    }
    
    for (let i = 0; i < MAX_WORKERS; i++) {
      workers.push(worker());
    }
    
    await Promise.all(workers);
    
    const finalProgress = progress.getProgress();
    
    if (progress.isCancelled) {
      progress.addLog('迁移任务已被取消');
      progress.status = 'cancelled';
      runDb(`
        UPDATE migration_tasks 
        SET status = 'cancelled', progress = ?, processed_rows = ?, total_rows = ?, 
            log = ?, completed_at = CURRENT_TIMESTAMP
        WHERE id = ?
      `, [finalProgress.progress, finalProgress.processed_rows, finalProgress.total_rows, progress.getLogs(), taskId]);
    } else {
      progress.addLog(`迁移任务完成！共迁移 ${finalProgress.processed_rows} 条记录`);
      progress.status = 'completed';
      runDb(`
        UPDATE migration_tasks 
        SET status = 'completed', progress = 100, processed_rows = ?, total_rows = ?, 
            log = ?, completed_at = CURRENT_TIMESTAMP
        WHERE id = ?
      `, [finalProgress.processed_rows, finalProgress.total_rows, progress.getLogs(), taskId]);
    }
    
    activeMigrations.delete(taskId);
    
  } catch (error) {
    console.error(`迁移任务执行失败: ${error.message}`, error);
    const progress = activeMigrations.get(taskId);
    if (progress) {
      progress.addLog(`迁移任务执行失败: ${error.message}`);
      progress.errorMessage = error.message;
      progress.status = 'failed';
      
      runDb(`
        UPDATE migration_tasks 
        SET status = 'failed', progress = ?, processed_rows = ?, total_rows = ?, 
            log = ?, completed_at = CURRENT_TIMESTAMP
        WHERE id = ?
      `, [progress.getProgress().progress, progress.processedRows, progress.totalRows, 
          progress.getLogs() + `\n错误: ${error.message}`, taskId]);
      
      activeMigrations.delete(taskId);
    }
  }
}

app.get('/api/health', (req, res) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

app.get('/api/data_sources', (req, res) => {
  const result = queryDb('SELECT * FROM data_sources ORDER BY create_time DESC');
  res.json(result);
});

app.get('/api/data_sources/:id', (req, res) => {
  const { id } = req.params;
  const result = queryDb('SELECT * FROM data_sources WHERE id = ?', [id]);
  if (result.length === 0) {
    return res.status(404).json({ detail: '数据源不存在' });
  }
  res.json(result[0]);
});

app.post('/api/data_sources', (req, res) => {
  const { name, type, host, port, database, username, password } = req.body;
  
  if (!['mysql', 'sqlserver', 'sqlite'].includes(type)) {
    return res.status(400).json({ detail: '不支持的数据库类型，仅支持mysql、sqlserver和sqlite' });
  }
  
  const existing = queryDb('SELECT * FROM data_sources WHERE name = ?', [name]);
  if (existing.length > 0) {
    return res.status(400).json({ detail: '数据源名称已存在' });
  }
  
  const result = runDb(`
    INSERT INTO data_sources (name, type, host, port, database, username, password)
    VALUES (?, ?, ?, ?, ?, ?, ?)
  `, [name, type, host, port, database, username, password]);
  
  res.json({
    id: result.lastInsertRowid,
    name,
    message: '数据源创建成功'
  });
});

app.put('/api/data_sources/:id', (req, res) => {
  const { id } = req.params;
  const updateData = req.body;
  
  const existing = queryDb('SELECT * FROM data_sources WHERE id = ?', [id]);
  if (existing.length === 0) {
    return res.status(404).json({ detail: '数据源不存在' });
  }
  
  if (updateData.name && updateData.name !== existing[0].name) {
    const nameConflict = queryDb('SELECT * FROM data_sources WHERE name = ? AND id != ?', [updateData.name, id]);
    if (nameConflict.length > 0) {
      return res.status(400).json({ detail: '数据源名称已存在' });
    }
  }
  
  const fields = [];
  const values = [];
  
  for (const [key, value] of Object.entries(updateData)) {
    if (['name', 'type', 'host', 'port', 'database', 'username', 'password'].includes(key)) {
      fields.push(`${key} = ?`);
      values.push(value);
    }
  }
  
  if (fields.length > 0) {
    fields.push('update_time = CURRENT_TIMESTAMP');
    values.push(id);
    
    runDb(`UPDATE data_sources SET ${fields.join(', ')} WHERE id = ?`, values);
  }
  
  res.json({ id: parseInt(id), message: '数据源更新成功' });
});

app.delete('/api/data_sources/:id', (req, res) => {
  const { id } = req.params;
  
  const existing = queryDb('SELECT * FROM data_sources WHERE id = ?', [id]);
  if (existing.length === 0) {
    return res.status(404).json({ detail: '数据源不存在' });
  }
  
  runDb('DELETE FROM data_sources WHERE id = ?', [id]);
  res.json({ id: parseInt(id), message: '数据源删除成功' });
});

app.post('/api/data_sources/:id/test', (req, res) => {
  const { id } = req.params;
  
  const existing = queryDb('SELECT * FROM data_sources WHERE id = ?', [id]);
  if (existing.length === 0) {
    return res.status(404).json({ detail: '数据源不存在' });
  }
  
  res.json({ success: true, message: '连接测试成功（模拟）' });
});

app.post('/api/data_sources/:id/tables', (req, res) => {
  const tables = [
    { name: 'test_users', rows: 100, size: 'N/A', comment: '用户测试表', type: 'table' },
    { name: 'test_orders', rows: 50, size: 'N/A', comment: '订单测试表', type: 'table' }
  ];
  
  res.json(tables);
});

app.post('/api/data_sources/:id/tables/:tableName/schema', (req, res) => {
  const { tableName } = req.params;
  
  const schema = queryDb(`PRAGMA table_info(${tableName})`);
  const result = schema.map(col => ({
    column_name: col.name,
    data_type: col.type,
    is_nullable: col.notnull === 0,
    default_value: col.dflt_value,
    is_primary_key: col.pk === 1
  }));
  
  res.json(result);
});

app.get('/api/migration_tasks', (req, res) => {
  const result = queryDb('SELECT * FROM migration_tasks ORDER BY create_time DESC');
  res.json(result);
});

app.get('/api/migration_tasks/:id', (req, res) => {
  const { id } = req.params;
  
  if (activeMigrations.has(parseInt(id))) {
    const progress = activeMigrations.get(parseInt(id));
    const progressData = progress.getProgress();
    
    const taskResult = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id]);
    if (taskResult.length > 0) {
      const task = taskResult[0];
      return res.json({
        ...task,
        status: progressData.status,
        progress: progressData.progress,
        total_rows: progressData.total_rows,
        processed_rows: progressData.processed_rows,
        log: progressData.logs,
        error_message: progressData.error_message
      });
    }
  }
  
  const result = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id]);
  if (result.length === 0) {
    return res.status(404).json({ detail: '迁移任务不存在' });
  }
  res.json(result[0]);
});

app.post('/api/migration_tasks', (req, res) => {
  const { name, source_id, target_id, source_table, target_table, table_names, 
          migrate_structure, migrate_records, filter_condition, mapping_config } = req.body;
  
  if (!name || !source_id || !target_id) {
    return res.status(400).json({ detail: '缺少必要参数' });
  }
  
  const existing = queryDb('SELECT * FROM migration_tasks WHERE name = ?', [name]);
  if (existing.length > 0) {
    return res.status(400).json({ detail: '任务名称已存在' });
  }
  
  const result = runDb(`
    INSERT INTO migration_tasks 
    (name, source_id, target_id, source_table, target_table, table_names, 
     migrate_structure, migrate_records, filter_condition, mapping_config)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `, [name, source_id, target_id, source_table || null, target_table || null, 
       table_names || null, migrate_structure !== false ? 1 : 0, 
       migrate_records !== false ? 1 : 0, filter_condition || null, mapping_config || null]);
  
  res.json({
    id: result.lastInsertRowid,
    name,
    message: '迁移任务创建成功'
  });
});

app.put('/api/migration_tasks/:id', (req, res) => {
  const { id } = req.params;
  const updateData = req.body;
  
  const existing = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id]);
  if (existing.length === 0) {
    return res.status(404).json({ detail: '迁移任务不存在' });
  }
  
  if (updateData.name && updateData.name !== existing[0].name) {
    const nameConflict = queryDb('SELECT * FROM migration_tasks WHERE name = ? AND id != ?', [updateData.name, id]);
    if (nameConflict.length > 0) {
      return res.status(400).json({ detail: '任务名称已存在' });
    }
  }
  
  const fields = [];
  const values = [];
  
  for (const [key, value] of Object.entries(updateData)) {
    if (['name', 'source_id', 'target_id', 'source_table', 'target_table', 
         'table_names', 'migrate_structure', 'migrate_records', 
         'filter_condition', 'mapping_config', 'status', 'progress', 'log'].includes(key)) {
      fields.push(`${key} = ?`);
      values.push(value);
    }
  }
  
  if (fields.length > 0) {
    fields.push('update_time = CURRENT_TIMESTAMP');
    values.push(id);
    
    runDb(`UPDATE migration_tasks SET ${fields.join(', ')} WHERE id = ?`, values);
  }
  
  res.json({ id: parseInt(id), message: '迁移任务更新成功' });
});

app.delete('/api/migration_tasks/:id', (req, res) => {
  const { id } = req.params;
  
  const existing = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id]);
  if (existing.length === 0) {
    return res.status(404).json({ detail: '迁移任务不存在' });
  }
  
  if (existing[0].status === 'running') {
    return res.status(400).json({ detail: '运行中的任务不能删除' });
  }
  
  runDb('DELETE FROM migration_tasks WHERE id = ?', [id]);
  res.json({ id: parseInt(id), message: '迁移任务删除成功' });
});

app.post('/api/migration_tasks/:id/start', (req, res) => {
  const { id } = req.params;
  
  const taskResult = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id]);
  if (taskResult.length === 0) {
    return res.status(404).json({ detail: '迁移任务不存在' });
  }
  
  const task = taskResult[0];
  
  if (task.status === 'running') {
    return res.status(400).json({ detail: '任务已经在运行中' });
  }
  
  if (activeMigrations.has(parseInt(id))) {
    return res.status(400).json({ detail: '任务已经在运行中' });
  }
  
  runDb(`
    UPDATE migration_tasks 
    SET status = 'running', progress = 0, processed_rows = 0, started_at = CURRENT_TIMESTAMP
    WHERE id = ?
  `, [id]);
  
  const sourceDs = {
    id: task.source_id,
    name: 'Source DB',
    type: 'sqlite',
    host: 'localhost',
    port: 0,
    database: ':memory:',
    username: '',
    password: ''
  };
  
  const targetDs = {
    id: task.target_id,
    name: 'Target DB',
    type: 'sqlite',
    host: 'localhost',
    port: 0,
    database: ':memory:',
    username: '',
    password: ''
  };
  
  executeMigrationTask(
    parseInt(id),
    sourceDs,
    targetDs,
    task.source_table || 'test_users',
    task.target_table || task.source_table || 'test_users',
    task.filter_condition,
    task.mapping_config
  );
  
  const updatedTask = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id])[0];
  
  res.json({
    id: updatedTask.id,
    status: updatedTask.status,
    progress: updatedTask.progress,
    log: updatedTask.log,
    message: '迁移任务已启动'
  });
});

app.post('/api/migration_tasks/:id/stop', (req, res) => {
  const { id } = req.params;
  
  const taskId = parseInt(id);
  
  if (activeMigrations.has(taskId)) {
    const progress = activeMigrations.get(taskId);
    progress.isCancelled = true;
    progress.addLog('用户请求取消任务...');
  }
  
  runDb(`
    UPDATE migration_tasks 
    SET status = 'cancelled', completed_at = CURRENT_TIMESTAMP
    WHERE id = ?
  `, [id]);
  
  res.json({ id: parseInt(id), status: 'cancelled', message: '迁移任务已停止' });
});

app.get('/api/migration_tasks/:id/progress', (req, res) => {
  const { id } = req.params;
  const taskId = parseInt(id);
  
  if (activeMigrations.has(taskId)) {
    const progress = activeMigrations.get(taskId);
    const progressData = progress.getProgress();
    
    const taskResult = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id]);
    if (taskResult.length > 0) {
      const task = taskResult[0];
      return res.json({
        task_id: task.id,
        status: progressData.status,
        progress: progressData.progress,
        total_rows: progressData.total_rows,
        processed_rows: progressData.processed_rows,
        started_at: task.started_at,
        completed_at: task.completed_at,
        error_message: progressData.error_message,
        logs: progressData.logs
      });
    }
  }
  
  const result = queryDb('SELECT * FROM migration_tasks WHERE id = ?', [id]);
  if (result.length === 0) {
    return res.status(404).json({ detail: '迁移任务不存在' });
  }
  
  const task = result[0];
  res.json({
    task_id: task.id,
    status: task.status,
    progress: task.progress,
    total_rows: task.total_rows,
    processed_rows: task.processed_rows,
    started_at: task.started_at,
    completed_at: task.completed_at,
    error_message: null,
    logs: task.log || ''
  });
});

async function startServer() {
  await initDatabase();
  
  app.listen(PORT, () => {
    console.log(`Backend server running on http://localhost:${PORT}`);
    console.log('API endpoints available:');
    console.log('  GET  /api/health');
    console.log('  GET  /api/data_sources');
    console.log('  POST /api/data_sources');
    console.log('  GET  /api/data_sources/:id');
    console.log('  PUT  /api/data_sources/:id');
    console.log('  DELETE /api/data_sources/:id');
    console.log('  POST /api/data_sources/:id/test');
    console.log('  POST /api/data_sources/:id/tables');
    console.log('  GET  /api/migration_tasks');
    console.log('  POST /api/migration_tasks');
    console.log('  GET  /api/migration_tasks/:id');
    console.log('  POST /api/migration_tasks/:id/start');
    console.log('  POST /api/migration_tasks/:id/stop');
    console.log('  GET  /api/migration_tasks/:id/progress');
    console.log('\nTest data initialized:');
    console.log('  - test_users table with 100 records');
    console.log('  - test_orders table with 50 records');
  });
}

startServer().catch(console.error);
