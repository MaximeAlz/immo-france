with source as (
    select * from {{ source('raw','insee_filosofi') }}
),

filtered as (
    select 
        geo as code_insee,
        geo_object as niveau_geo,
        cast(time_period as int) as annee_revenus,
        filosofi_measure as indicateur,
        CAST(replace(obs_value,',','.') as numeric) as valeur
    from source
    where geo_object in('COM','ARM')
        and filosofi_measure in('MED_SL','PR_MD60')
),

pivoted as (
    select 
        code_insee,
        niveau_geo,
        annee_revenus,
        max(CASE when indicateur like 'MED_SL' THEN valeur END) as niveau_vie_median,
        max(CASE when indicateur like 'PR_MD60' then valeur END) as taux_pauvrete
    from filtered
    group by code_insee, niveau_geo, annee_revenus
)

select * from pivoted
