import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { S } from '../../i18n/strings'
import styles from '../../styles/app.module.css'

export interface Column<T> {
  key: string
  header: string
  render: (row: T) => ReactNode
  sortValue?: (row: T) => string | number
}

interface DataTableProps<T> {
  columns: Column<T>[]
  data: T[]
  rowKey: (row: T) => string | number
  pageSize?: number
  onRowClick?: (row: T) => void
  selectable?: boolean
  selectedKeys?: Set<string | number>
  onSelectionChange?: (keys: Set<string | number>) => void
  emptyTitle?: string
  emptyHint?: string
}

export function DataTable<T>({
  columns,
  data,
  rowKey,
  pageSize = 10,
  onRowClick,
  selectable = false,
  selectedKeys,
  onSelectionChange,
  emptyTitle = S.emptyDefault,
  emptyHint,
}: DataTableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(null)
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc')
  const [page, setPage] = useState(1)

  useEffect(() => {
    setPage(1)
  }, [data.length])

  const sorted = useMemo(() => {
    if (!sortKey) return data
    const col = columns.find((c) => c.key === sortKey)
    if (!col?.sortValue) return data
    const copy = [...data]
    copy.sort((a, b) => {
      const av = col.sortValue!(a)
      const bv = col.sortValue!(b)
      if (av === bv) return 0
      const cmp = av > bv ? 1 : -1
      return sortDir === 'asc' ? cmp : -cmp
    })
    return copy
  }, [data, columns, sortKey, sortDir])

  const totalPages = Math.max(1, Math.ceil(sorted.length / pageSize))
  const safePage = Math.min(page, totalPages)
  const rows = sorted.slice((safePage - 1) * pageSize, safePage * pageSize)

  const toggleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir(sortDir === 'asc' ? 'desc' : 'asc')
    } else {
      setSortKey(key)
      setSortDir('asc')
    }
  }

  const allPageKeys = rows.map(rowKey)
  const allSelected =
    selectable && allPageKeys.length > 0 && allPageKeys.every((k) => selectedKeys?.has(k))

  const toggleAll = () => {
    if (!onSelectionChange) return
    const next = new Set(selectedKeys ?? [])
    if (allSelected) {
      allPageKeys.forEach((k) => next.delete(k))
    } else {
      allPageKeys.forEach((k) => next.add(k))
    }
    onSelectionChange(next)
  }

  const toggleOne = (key: string | number) => {
    if (!onSelectionChange) return
    const next = new Set(selectedKeys ?? [])
    if (next.has(key)) next.delete(key)
    else next.add(key)
    onSelectionChange(next)
  }

  if (data.length === 0) {
    return (
      <div className={styles.emptyState}>
        <div className={styles.emptyIcon}>∅</div>
        <div>{emptyTitle}</div>
        {emptyHint && <div className={styles.dim}>{emptyHint}</div>}
      </div>
    )
  }

  return (
    <div>
      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              {selectable && (
                <th className={styles.noSort} style={{ width: 32 }}>
                  <input
                    type="checkbox"
                    checked={allSelected}
                    onChange={toggleAll}
                    aria-label={S.btnSelectAll}
                  />
                </th>
              )}
              {columns.map((col) => (
                <th
                  key={col.key}
                  className={col.sortValue ? '' : styles.noSort}
                  onClick={col.sortValue ? () => toggleSort(col.key) : undefined}
                >
                  {col.header}
                  {sortKey === col.key ? (sortDir === 'asc' ? ' ↑' : ' ↓') : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const key = rowKey(row)
              return (
                <tr
                  key={key}
                  className={onRowClick ? styles.clickableRow : ''}
                  onClick={() => onRowClick?.(row)}
                >
                  {selectable && (
                    <td onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={selectedKeys?.has(key) ?? false}
                        onChange={() => toggleOne(key)}
                        aria-label={`${S.btnSelectAll} ${key}`}
                      />
                    </td>
                  )}
                  {columns.map((col) => (
                    <td key={col.key}>{col.render(row)}</td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className={styles.pagination}>
        <span>
          {S.total}: {sorted.length}
        </span>
        <div className={styles.row}>
          <button
            type="button"
            className={styles.button}
            disabled={safePage <= 1}
            onClick={() => setPage(safePage - 1)}
          >
            {S.prev}
          </button>
          <span>
            {S.page} {safePage} / {totalPages}
          </span>
          <button
            type="button"
            className={styles.button}
            disabled={safePage >= totalPages}
            onClick={() => setPage(safePage + 1)}
          >
            {S.next}
          </button>
        </div>
      </div>
    </div>
  )
}
