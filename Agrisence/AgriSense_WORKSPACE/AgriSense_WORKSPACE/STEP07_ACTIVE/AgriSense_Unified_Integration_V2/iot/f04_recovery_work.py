"""Per-invocation shared budget for recovery and nested receipt consumers."""
from contextvars import ContextVar
from dataclasses import dataclass, field


class RecoveryBudgetExhausted(RuntimeError):
    """Incomplete work, never evidence that a receipt is absent."""


CURRENT = ContextVar('f04_recovery_budget', default=None)


@dataclass
class RecoveryWork:
    max_commands: int = 10
    max_rows: int = 64
    max_decodes: int = 64
    max_attempts: int = 10
    commands: int = 0
    rows: int = 0
    decodes: int = 0
    attempts: int = 0
    lookups: int = 0
    f01_reserved: int = 0
    f01_validations: int = 0
    exhausted: bool = False
    command_cache: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        for name, ceiling in (('max_commands', 10), ('max_rows', 64),
                              ('max_decodes', 64), ('max_attempts', 10)):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValueError(name + ' must be an integer from 1 to ' + str(ceiling))

    def require(self, name, amount=1):
        limit = getattr(self, 'max_' + name)
        if getattr(self, name) + amount > limit:
            self.exhausted = True
            raise RecoveryBudgetExhausted(name + ' budget exhausted')

    def charge(self, name, amount=1):
        self.require(name, amount)
        setattr(self, name, getattr(self, name) + amount)

    def one(self, conn, sql, params):
        self.require('rows')
        self.lookups += 1
        row = conn.execute(sql, params).fetchone()
        if row is not None:
            self.charge('rows')
        return row

    def two(self, conn, sql, params):
        self.require('rows', 2)
        self.lookups += 1
        rows = conn.execute(sql, params).fetchall()
        self.charge('rows', len(rows))
        return rows

    def command(self, conn, command_id):
        """Read a command row once per invocation, sharing its projections.

        Owned recovery has an exclusive cooperating-writer lease. The cache lasts
        only this invocation and is never persisted or used as owner authority.
        This avoids repeatedly fetching the same RUN/STOP row during nested proof
        validation while still charging each actual command-row fetch.
        """
        if command_id not in self.command_cache:
            self.require('commands')
            cursor = conn.execute('SELECT * FROM f03_command_ledger WHERE command_id=?', (command_id,))
            row = cursor.fetchone()
            self.charge('commands')
            self.command_cache[command_id] = (None if row is None else
                dict(zip((column[0] for column in cursor.description), tuple(row))))
        return self.command_cache[command_id]

    def snapshot(self):
        return {key: getattr(self, key) for key in (
            'commands', 'rows', 'decodes', 'attempts', 'lookups', 'f01_reserved', 'f01_validations', 'exhausted',
            'max_commands', 'max_rows', 'max_decodes', 'max_attempts')}


def payload_decode():
    work = CURRENT.get()
    if work is not None:
        work.charge('decodes')


def command_projection(conn, command_id, columns):
    """Read a fixed command projection, cached only during owned recovery."""
    work = CURRENT.get()
    if work is None:
        return conn.execute('SELECT '+','.join(columns)+' FROM f03_command_ledger WHERE command_id=?',
                            (command_id,)).fetchone()
    row = work.command(conn, command_id)
    return tuple(row[name] for name in columns) if row is not None else None


def nested_attempt():
    """Charge each nested consuming/validation attempt, not only the outer call."""
    work = CURRENT.get()
    if work is not None:
        work.charge('attempts')


def charge_f01_validation():
    """Conservatively reserve F01 strict JSON work at the consuming boundary.

    The frozen accepted F01 validator parses one wrapper and, for a resource
    message, at most one resource-key JSON document. Reserve both before entry,
    including for malformed messages and early rejection. The charge is an upper
    bound, not a claim that every validation executes exactly two parses.
    """
    work = CURRENT.get()
    if work is not None:
        work.charge('decodes', 2)
        work.f01_reserved += 2
        work.f01_validations += 1


def charge_wire_revalidation():
    """Reserve issued-wire JSON plus both possible frozen F01 strict parses.

    F03's wire revalidator loads the durable content once and invokes the
    unchanged F01 validator through bind_wire_command once. Reservation happens
    atomically before entering it; unused work is conservatively charged.
    """
    work = CURRENT.get()
    if work is not None:
        work.charge('decodes', 3)
        work.f01_reserved += 2
        work.f01_validations += 1
