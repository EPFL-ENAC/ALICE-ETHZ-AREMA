version=$(shell date +%FT%H:%M)
bucket=10208-fcd9acb029f419e6493edf97f4592b96
folder=arema
# s5cmd does not read ~/.s3cfg: reuse its keys and point to the EPFL endpoint
export AWS_ACCESS_KEY_ID ?= $(shell sed -n 's/^access_key *= *//p' ~/.s3cfg)
export AWS_SECRET_ACCESS_KEY ?= $(shell sed -n 's/^secret_key *= *//p' ~/.s3cfg)
export AWS_REGION ?= us-east-1
s5cmd=s5cmd --endpoint-url https://s3.epfl.ch

help:
	@echo s3://${bucket}/${folder}/

cdn-maps:
	${s5cmd} cp --acl public-read geojson s3://${bucket}/${folder}/maps/${version}/
	${s5cmd} cp --acl public-read raster s3://${bucket}/${folder}/maps/${version}/

tif: tif-info tif-crs tif-cog

tif-info:
	gdalinfo work/${name}.tif

# convert CRS
tif-crs:
	cd work && \
	rm -f ${name}_4326.tif && \
	gdalwarp -s_srs EPSG:2056 -t_srs EPSG:4326 ${name}.tif ${name}_4326.tif -co COMPRESS=DEFLATE

# convert to COG
tif-cog:
	cd work && \
	rm -f ${name}_4326_cog.tif && \
	gdal_translate ${name}_4326.tif ${name}_4326_cog.tif -of COG -co COMPRESS=DEFLATE -co TILING_SCHEME=GoogleMapsCompatible && \
	gdalinfo ${name}_4326_cog.tif | grep -i "overviews\|byte order\|http"

tif-revert:
	cd work && \
	gdal_calc.py -A ${name}.tif --outfile=${name}_r.tif --calc="${max}-A" --NoDataValue=0

tif-nodata:
	cd work && \
	gdal_translate -a_nodata ${value} ${name}.tif ${name}_nodata.tif

pmtiles:
	for f in geojson/*.geojson; do \
		base=$$(basename $$f .geojson); \
		tippecanoe -zg -o geojson/$$base.pmtiles --drop-densest-as-needed --extend-zooms-if-still-dropping --force $$f; \
	done


cdn:
	${s5cmd} cp --acl public-read ${version} s3://${bucket}/${folder}/

sync:
	${s5cmd} sync 's3://${bucket}/${folder}/${version}/*' ${version}-local/

# usage: make rm path=maps/2025-01-01T10:00
rm:
	@test -n "${path}" || { echo "usage: make rm path=<folder>"; exit 1; }
	@${s5cmd} --dry-run rm 's3://${bucket}/${folder}/${path}/*'
	@printf "Delete s3://${bucket}/${folder}/${path}/ ? [y/N] " && read ans && [ "$$ans" = y ]
	${s5cmd} rm 's3://${bucket}/${folder}/${path}/*'
