import { Link } from '@tanstack/react-router'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/Table'
import { DriverCodeBadge } from './DriverCodeBadge'
import type { DriverSummary } from '@/api/types'

interface DriverTableProps {
  drivers: DriverSummary[]
}

export function DriverTable({ drivers }: DriverTableProps) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-16">Code</TableHead>
          <TableHead>Driver</TableHead>
          <TableHead className="hidden sm:table-cell">Nationality</TableHead>
          <TableHead className="hidden md:table-cell w-16 text-right">#</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {drivers.map((driver) => (
          <TableRow key={driver.driver_id}>
            <TableCell>
              <Link to="/drivers/$driverId" params={{ driverId: driver.driver_id }}>
                <DriverCodeBadge code={driver.code} surname={driver.surname} size="sm" />
              </Link>
            </TableCell>
            <TableCell>
              <Link
                to="/drivers/$driverId"
                params={{ driverId: driver.driver_id }}
                className="hover:text-primary transition-colors"
              >
                <span className="font-medium">{driver.forename} {driver.surname}</span>
              </Link>
            </TableCell>
            <TableCell className="hidden sm:table-cell text-muted text-sm">
              {driver.nationality ?? '—'}
            </TableCell>
            <TableCell className="hidden md:table-cell text-right timing-mono text-muted text-sm">
              {driver.permanent_number ?? '—'}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
