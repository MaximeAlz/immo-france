select
    code                 as code_insee,
    nom                  as nom_commune,
    code_departement,
    code_region,
    population::int      as population,
    type                 as type_commune
from {{ source('raw', 'communes') }}