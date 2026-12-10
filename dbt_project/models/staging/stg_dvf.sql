with source as (
    select * from {{ source('raw','dvf') }}
),

renamed as (
    SELECT
        to_date(date_mutation, 'DD/MM/YYYY') as date_mutation,
        nature_mutation,
        CAST(replace(valeur_fonciere, ',', '.') AS numeric(15,2)) as valeur_fonciere,
        cast(no_disposition as int) as numero_disposition,

        code_departement,
        CASE
            WHEN length(code_departement) = 3
                THEN code_departement || lpad(code_commune,2,'0')
            ELSE code_departement || lpad(code_commune,3 ,'0')
        END as code_insee,
        commune as nom_commune,
        code_postal,
        CASE
            WHEN length(code_departement) = 3
                THEN code_departement || lpad(code_commune, 2, '0')
            ELSE code_departement || lpad(code_commune, 3, '0')
        END
        || coalesce(prefixe_de_section, '000')
        || lpad(section, 2, '0')
        || lpad(no_plan, 4, '0') as id_parcelle,

        type_local, 
        CAST(replace(surface_reelle_bati, ',','.') AS numeric) as surface_bati_m2,
        CAST(nombre_pieces_principales as int) as nb_pieces,
        CAST(replace(surface_terrain, ',','.') AS numeric) as surface_terrain_m2,
        CAST(nombre_de_lots as int) as nb_lots,
        _source_file as source_file
    FROM source
)

select * from renamed