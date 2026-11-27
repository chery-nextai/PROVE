


def dialect_system(system, state):
    dialect=getattr(state.schema,'dialect','sqlite')
    return system if dialect=='sqlite' else system.replace('SQLite',{'postgres':'PostgreSQL','mysql':'MySQL'}[dialect])
