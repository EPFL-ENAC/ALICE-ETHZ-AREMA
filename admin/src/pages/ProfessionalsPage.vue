<template>
  <q-page>
    <div class="text-h5 q-pa-md">{{ t('professionals') }}</div>
    <q-separator />
    <div class="q-pa-md">
      <q-table
        flat
        ref="tableRef"
        :rows="rows"
        :columns="columns"
        row-key="id"
        v-model:pagination="pagination"
        :loading="loading"
        :filter="filter"
        binary-state-sort
        @request="onRequest"
        :rows-per-page-options="[10, 25, 50, 0]"
      >
        <template v-slot:top>
          <q-btn
            v-if="authStore.isAdmin || authStore.isReviewer || authStore.isContributor"
            size="sm"
            color="primary"
            :disable="loading"
            :label="t('add')"
            icon="add"
            @click="onAdd"
          />
          <q-btn-dropdown
            v-if="authStore.isAdmin"
            size="sm"
            color="primary"
            :label="t('importer.import')"
            class="on-right"
          >
            <q-list>
              <q-item clickable v-close-popup @click="onShowIGLehmImport">
                <q-item-section>
                  <q-item-label>IG Lehm</q-item-label>
                </q-item-section>
              </q-item>
            </q-list>
          </q-btn-dropdown>
          <q-btn
            v-if="authStore.isAdmin"
            size="sm"
            color="primary"
            :disable="loading"
            :label="t('index_all')"
            icon="manage_search"
            @click="onIndex"
            class="on-right"
          />
          <q-space />
          <taxonomy-select
            v-model="types"
            entity-type="professional"
            path="type"
            :label="t('types')"
            multiple
            dense
            style="min-width: 200px"
            class="q-mr-md"
            @update:model-value="onRefresh"
          />
          <q-input dense debounce="300" v-model="filter" clearable>
            <template v-slot:append>
              <q-icon name="search" />
            </template>
          </q-input>
          <entity-filters v-model="listFilters" class="full-width q-mt-sm" />
          <div style="width: 100%" class="q-mt-md">
            <map-view
              :features="features"
              :center="[6.632273, 46.519962]"
              :zoom="6"
              :minZoom="10"
              :maxZoom="18"
              height="300px"
            />
          </div>
        </template>
        <template v-slot:body-cell-name="props">
          <q-td :props="props">
            <span :class="!authStore.canEdit(props.row) ? 'text-grey-7' : 'text-weight-bold'">{{
              props.value
            }}</span>
          </q-td>
        </template>
        <template v-slot:body-cell-types="props">
          <q-td :props="props">
            <q-badge
              color="accent"
              v-for="type in props.value"
              :key="type"
              :label="type"
              class="q-mr-sm"
            />
          </q-td>
        </template>
        <template v-slot:body-cell-web="props">
          <q-td :props="props">
            <a
              v-if="isWebUrl(props.value)"
              :href="props.value"
              target="_blank"
              rel="noopener noreferrer"
              class="epfl"
              >{{ props.value }}</a
            >
            <span v-else>{{ props.value }}</span>
          </q-td>
        </template>
        <template v-slot:body-cell-address="props">
          <q-td :props="props" style="max-width: 200px; white-space: inherit">
            {{ props.value }}
          </q-td>
        </template>
        <template v-slot:body-cell-radius="props">
          <q-td :props="props">
            <q-chip size="sm">{{ props.value }} km</q-chip>
          </q-td>
        </template>
        <template v-slot:body-cell-published="props">
          <q-td :props="props">
            <div
              :title="
                props.row.published_at === undefined
                  ? t('not_published')
                  : t('published_on', { date: toDatetimeString(props.row.published_at) })
              "
            >
              <q-icon name="star_outline" v-if="props.row.published_at === undefined" size="sm" />
              <q-icon
                name="star_half"
                v-else-if="isDatetimeBefore(props.row.published_at, props.row.updated_at)"
                size="sm"
              />
              <q-icon name="star" v-else size="sm" />
            </div>
          </q-td>
        </template>
        <template v-slot:body-cell-state="props">
          <q-td :props="props">
            <entity-state-btn :entity="props.row" type="professional" @state-changed="onRefresh" />
          </q-td>
        </template>
        <template v-slot:body-cell-assigned_to="props">
          <q-td :props="props">
            <entity-assignee-btn
              :entity="props.row"
              type="professional"
              @assignee-changed="onRefresh"
            />
          </q-td>
        </template>
        <template v-slot:body-cell-action="props">
          <q-td :props="props">
            <entity-actions-btn :entity="props.row" @action="onAction(props.row, $event)" />
          </q-td>
        </template>
      </q-table>

      <professional-dialog
        v-if="selected"
        v-model="showEditDialog"
        :item="selected"
        :original="original"
        :read-only="readOnly"
        @saved="onRefresh"
      />

      <IGLehmSpecialistImporterDialog v-model="showIGLehmImporter" @import="onIGLehmImport" />
    </div>
  </q-page>
</template>

<script setup lang="ts">
import type { Filter, Option, Query } from '@/components/models';
import type { IGLehmSpecialist, Professional } from '@/models';
import { makePaginationRequestHandler } from '@/utils/pagination';
import type { PaginationOptions } from '@/utils/pagination';
import MapView from '@/components/MapView.vue';
import ProfessionalDialog from '@/components/ProfessionalDialog.vue';
import { toDatetimeString, isDatetimeBefore } from '@/utils/time';
import { notifyError, notifySuccess } from '@/utils/notify';
import TaxonomySelect from '@/components/TaxonomySelect.vue';
import type { Alignment } from '@/components/models';
import type { Feature, Polygon } from 'geojson';
import EntityActionsBtn from '@/components/EntityActionsBtn.vue';
import EntityStateBtn from '@/components/EntityStateBtn.vue';
import EntityAssigneeBtn from '@/components/EntityAssigneeBtn.vue';
import EntityFilters from '@/components/EntityFilters.vue';
import IGLehmSpecialistImporterDialog from '@/components/importer/IGLehmSpecialistImporterDialog.vue';
import type { IGLehmSpecialistSummary } from '@/models';
import { geocoderApi } from '@/utils/geocoder';

const { t } = useI18n({ useScope: 'global' });
const authStore = useAuthStore();
const taxonomyStore = useTaxonomyStore();
const importerService = useImporterService();
const services = useServices();
const service = services.make('professional');
//const serviceType = services.make('professional-type');

const columns = computed(() => {
  const cols = [
    {
      name: 'id',
      required: true,
      label: 'ID',
      align: 'left' as Alignment,
      field: 'id',
      style: 'width: 20px',
      sortable: true,
    },
    {
      name: 'name',
      required: true,
      label: t('name'),
      align: 'left' as Alignment,
      field: 'name',
      sortable: true,
    },
    {
      name: 'published',
      required: true,
      label: t('published'),
      align: 'left' as Alignment,
      field: 'published_at',
      sortable: false,
      style: 'width: 50px',
    },
    {
      name: 'state',
      required: true,
      label: t('state'),
      align: 'left' as Alignment,
      field: 'state',
      sortable: true,
      style: 'min-width: 120px',
    },
    {
      name: 'assigned_to',
      required: true,
      label: t('assigned_to'),
      align: 'left' as Alignment,
      field: 'assigned_to',
      sortable: true,
    },
    {
      name: 'types',
      required: true,
      label: t('types'),
      align: 'left' as Alignment,
      field: 'types',
      format: (val: string[] | undefined) => (val ? val.map(getTypeLabel) : []),
      sortable: true,
    },
    {
      name: 'web',
      required: true,
      label: t('website'),
      align: 'left' as Alignment,
      field: 'web',
      sortable: true,
    },
    {
      name: 'address',
      required: true,
      label: t('address'),
      align: 'left' as Alignment,
      field: 'address',
      sortable: true,
    },
    {
      name: 'radius',
      required: true,
      label: t('areaDelivery'),
      align: 'left' as Alignment,
      field: 'radius',
      sortable: false,
    },
    {
      name: 'building_materials',
      required: true,
      label: t('building_materials'),
      align: 'left' as Alignment,
      field: (row: Professional) => {
        return row.building_materials
          ? row.building_materials.map((bm) => bm.name).join(', ')
          : '-';
      },
      sortable: false,
    },
    {
      name: 'technical_constructions',
      required: true,
      label: t('technical_constructions'),
      align: 'left' as Alignment,
      field: (row: Professional) => {
        return row.technical_constructions
          ? row.technical_constructions.map((bm) => bm.name).join(', ')
          : '-';
      },
      sortable: false,
    },
    {
      name: 'created_by',
      required: true,
      label: t('created_by'),
      align: 'left' as Alignment,
      field: 'created_by',
      sortable: true,
    },
    {
      name: 'updated_at',
      required: true,
      label: t('last_modification'),
      align: 'left' as Alignment,
      field: 'updated_at',
      format: toDatetimeString,
      sortable: true,
    },
  ];

  if (authStore.isAdmin || authStore.isReviewer || authStore.isContributor) {
    cols.splice(2, 0, {
      name: 'action',
      align: 'right' as Alignment,
      label: '',
      field: 'action',
      required: false,
      sortable: false,
      style: 'min-width: 100px',
    });
  }

  return cols;
});

const selected = ref<Professional>();
const original = ref<Professional | null | undefined>();
const showEditDialog = ref(false);
const readOnly = ref(false);
const tableRef = ref();
const rows = ref<Professional[]>([]);
const types = ref<string[] | null>(null);
const filter = ref('');
const listFilters = ref<Filter[]>([]);
const loading = ref(false);
const pagination = ref<PaginationOptions>({
  sortBy: 'name',
  descending: false,
  page: 1,
  rowsPerPage: 50,
});
const professionalTypes = ref<Option[]>([]);
const showIGLehmImporter = ref(false);

onMounted(() => {
  onRefresh();
  const types = taxonomyStore.getTaxonomyNode('professional', 'type');
  if (types) {
    professionalTypes.value = taxonomyStore.asOptions('professional', types, 'type');
  } else {
    console.warn('No taxonomy found for professional type');
  }
});

const features = computed(() => {
  return rows.value.map((row) => {
    return {
      type: 'Feature',
      id: row.id,
      properties: {
        name: row.name,
        description: row.description,
        address: row.address,
        circleRadius: row.radius,
      },
      geometry: {
        type: 'Polygon',
        coordinates: [[asPoint(row), asPoint(row), asPoint(row), asPoint(row)]],
      },
    } as Feature<Polygon>;
  });
});

// web is user-entered: only link http(s) URLs, never javascript:/data:
function isWebUrl(value?: string | null) {
  return /^https?:\/\//i.test(value ?? '');
}

function asPoint(professional: Professional) {
  return [professional.long, professional.lat];
}

function fetchFromServer(
  startRow: number,
  count: number,
  sortBy: string,
  descending: boolean,
  filter?: string,
) {
  const query: Query = {
    $skip: startRow,
    $limit: count,
    $sort: [sortBy, descending],
  };
  const queryFilter = { $and: [...listFilters.value] as Array<Record<string, unknown>> };
  query.filter = queryFilter;
  if (types.value?.length) {
    queryFilter.$and.push({
      $or: types.value.map((val) => {
        return {
          types: {
            $contains: [val],
          },
        };
      }),
    });
  }
  if (filter) {
    const criteria = [
      {
        name: {
          $ilike: `%${filter}%`,
        },
      },
      {
        address: {
          $ilike: `%${filter}%`,
        },
      },
    ];
    queryFilter.$and.push({
      $or: criteria,
    });
  }
  return service
    .find(query)
    .then((result) => {
      rows.value = result.data;
      loading.value = false;
      return result;
    })
    .catch(notifyError);
}

const onRequest = makePaginationRequestHandler(fetchFromServer, pagination);

watch(listFilters, onRefresh);

function onIndex() {
  loading.value = true;
  void service
    .index()
    .then((result) => {
      notifySuccess(t('all_items_indexed', { count: result }));
      onRefresh();
    })
    .catch(notifyError)
    .finally(() => {
      loading.value = false;
    });
}

function onAdd() {
  selected.value = { name: '' };
  original.value = undefined;
  showEditDialog.value = true;
}

function onRefresh() {
  tableRef.value.requestServerInteraction();
}

function onAction(item: Professional, action: string) {
  switch (action) {
    case 'edit':
      onEdit(item);
      break;
    case 'view':
      onView(item);
      break;
    case 'publish':
      onPublish(item);
      break;
    case 'unpublish':
      onUnpublish(item);
      break;
    case 'remove':
      onRemove(item);
      break;
    case 'lock':
      onToggleLock(item);
      break;
    default:
      console.warn(`Unknown action: ${action}`);
  }
}

function onEdit(resource: Professional) {
  selected.value = { ...resource };
  original.value = JSON.parse(JSON.stringify(resource)) as Professional;
  readOnly.value = false;
  showEditDialog.value = true;
}

function onView(resource: Professional) {
  selected.value = { ...resource };
  original.value = JSON.parse(JSON.stringify(resource)) as Professional;
  readOnly.value = true;
  showEditDialog.value = true;
}

function onPublish(item: Professional) {
  if (!item.id) return;
  void service.publish(item.id).then(onRefresh).catch(notifyError);
}

function onUnpublish(item: Professional) {
  if (!item.id) return;
  void service.unpublish(item.id).then(onRefresh).catch(notifyError);
}

function onToggleLock(item: Professional) {
  if (!item.id) return;
  void service
    .setState(item.id, item.state === 'locked' ? 'draft' : 'locked')
    .then(onRefresh)
    .catch(notifyError);
}

function onRemove(item: Professional) {
  if (!item.id) return;
  void service.remove(item.id).then(onRefresh).catch(notifyError);
}

function getTypeLabel(val: string): string {
  return professionalTypes.value.find((opt) => opt.value === val)?.label || val;
}

function onShowIGLehmImport() {
  showIGLehmImporter.value = true;
}

async function onIGLehmImport(project: IGLehmSpecialistSummary | null) {
  if (!project) return;

  function list_to_md(title: string, list: string[] | undefined): string {
    if (!list || list.length === 0) {
      return '';
    }
    const md = `**${title}**\n`;
    return md + list.map((item) => `* ${item}`).join('\n');
  }

  try {
    const data: IGLehmSpecialist = await importerService.fetchIGLehmSpecialist(project.cId);
    if (data.address) {
      try {
        const { features } = await geocoderApi.forwardGeocode({
          query: data.address,
          limit: 5,
          countries: [],
        });
        if (features && features.length) {
          const feature = features[0];
          data.lat = feature.geometry.coordinates[1];
          data.long = feature.geometry.coordinates[0];
        } else {
          console.warn('No geocoding results for location:', data.address);
        }
      } catch (error) {
        console.error('Error geocoding location:', error);
      }
    }
    const specialist_professional = {
      name: data.title,
      article_top: data.description || '',
      description: [
        list_to_md(t('importer.sectors'), data.sectors),
        list_to_md(t('importer.fields'), data.specialityFields),
      ].join('\n\n'),
      external_links: data.pageUrl ? `[IG Lehm: ${data.title}](${data.pageUrl})` : '',
      address: data.address || '',
      long: data.long,
      lat: data.lat,
      email: data.email || '',
      web: data.website || '',
      tel: data.phone || data.mobile || '',
      files: data.images
        ? data.images.map((image) => ({
            url: image.url,
            legend: image.description || '',
          }))
        : [],
      source: `iglehm:${data.cId}`,
      related_sources: data.projects ? data.projects.map((proj) => `iglehm:${proj.cId}`) : [],
      state: 'draft',
    } as Professional;
    if (data.professional_id) {
      service
        .get(`${data.professional_id}`)
        .then((professional) => {
          selected.value = professional as Professional;
          original.value = JSON.parse(JSON.stringify(professional)) as Professional;
          // update professional with IG Lehm data
          // except name and external_links which should be preserved
          selected.value.article_top = specialist_professional.article_top || '';
          selected.value.description = specialist_professional.description || '';
          selected.value.address = specialist_professional.address || '';
          selected.value.email = specialist_professional.email || '';
          selected.value.web = specialist_professional.web || '';
          selected.value.tel = specialist_professional.tel || '';
          if (specialist_professional.files?.length) {
            // append files not already in professional's file list
            const existingUrls = new Set(selected.value.files?.map((f) => f.url));
            const newFiles = specialist_professional.files.filter((f) => !existingUrls.has(f.url));
            selected.value.files = [...(selected.value.files || []), ...newFiles];
          }
          showEditDialog.value = true;
        })
        .catch(notifyError);
    } else {
      selected.value = specialist_professional;
      original.value = undefined;
      showEditDialog.value = true;
    }
  } catch (error) {
    notifyError(error);
  }
}
</script>
