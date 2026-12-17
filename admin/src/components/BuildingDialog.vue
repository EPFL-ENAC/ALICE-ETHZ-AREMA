<template>
  <q-dialog v-model="showDialog" persistent @hide="onHide">
    <q-card class="dialog-xl">
      <q-card-actions>
        <div class="text-h6 q-ml-sm">{{ t(readOnly ? 'view' : editMode ? 'edit' : 'add') }}</div>
        <q-space />
        <q-btn flat icon="close" color="primary" @click="onClose" />
      </q-card-actions>
      <q-separator />

      <q-card-section>
        <q-banner v-if="!readOnly" dense rounded class="bg-blue-1 text-grey-9 q-mb-sm">
          <template #avatar>
            <q-icon name="translate" color="primary" />
          </template>
          {{ t('regional_language_hint') }}
        </q-banner>
        <q-tabs v-model="tab" dense align="left" no-caps>
          <q-tab name="general" :label="t('general') + ' *'" />
          <q-tab name="location" :label="t('location') + ' *'" />
          <q-tab name="multimedia" :label="t('multimedia') + ' *'" />
          <q-tab name="relations" :label="t('relations')" />
          <q-tab name="credits" :label="t('credits') + ' *'" />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab">
          <q-tab-panel name="general" class="q-pl-none q-pr-none">
            <div class="row q-mb-md q-col-gutter-md">
              <div class="col-12 col-sm-3">
                <q-input
                  :disable="readOnly"
                  filled
                  v-model="selected.name"
                  :label="t('name') + ' *'"
                />
              </div>
              <div class="col-12 col-sm-3">
                <taxonomy-select
                  :disable="readOnly"
                  v-model="selected.type"
                  entity-type="building"
                  path="type"
                  :label="t('type') + ' *'"
                />
              </div>
              <div class="col-12 col-sm-3">
                <taxonomy-select
                  :disable="readOnly"
                  v-model="selected.status"
                  entity-type="building"
                  path="status"
                  :label="t('status')"
                />
              </div>
              <div class="col-12 col-sm-3">
                <taxonomy-select
                  :disable="readOnly"
                  v-model="selected.materials"
                  entity-type="natural-resource"
                  path="type"
                  :label="t('materials')"
                  multiple
                />
              </div>
            </div>
            <div class="row q-mb-md q-col-gutter-md">
              <div class="col-12 col-sm-4">
                <q-input
                  :disable="readOnly"
                  filled
                  v-model="selected.client"
                  :label="t('client')"
                />
              </div>
              <div class="col-12 col-sm-4">
                <q-input
                  :disable="readOnly"
                  filled
                  v-model.number="selected.gross_internal_area"
                  type="number"
                  :label="t('gross_internal_area')"
                  :hint="t('gross_internal_area_hint')"
                />
              </div>
              <div class="col-12 col-sm-4">
                <q-input
                  :disable="readOnly"
                  filled
                  v-model.number="selected.year"
                  type="number"
                  :label="t('year_of_construction')"
                />
              </div>
            </div>
            <text-input
              :disable="readOnly"
              v-model="selected.description"
              required
              :original="original?.description"
              :label="t('description') + ' *'"
              :taxonomy-type="'*'"
              help="building-description"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.article_top"
              :original="original?.article_top"
              :label="t('article_top')"
              :taxonomy-type="'*'"
              help="building-article-top"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.article_bottom"
              :original="original?.article_bottom"
              :label="t('article_bottom')"
              :taxonomy-type="'*'"
              help="building-article-bottom"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.side_note"
              :original="original?.side_note"
              :label="t('side_note')"
              help="building-side-note"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.external_links"
              :original="original?.external_links"
              :label="t('external_links')"
              help="building-links"
              class="q-mb-md"
            />
          </q-tab-panel>
          <q-tab-panel name="location" class="q-pl-none q-pr-none">
            <point-map-input
              :disable="readOnly"
              v-model="location"
              height="400px"
              @update:model-value="onPointInputUpdated"
            ></point-map-input>
          </q-tab-panel>
          <q-tab-panel name="multimedia" class="q-pl-none q-pr-none">
            <files-input :disable="readOnly" v-if="selected.files" v-model="selected.files" />
          </q-tab-panel>
          <q-tab-panel name="relations" class="q-pl-none q-pr-none">
            <q-select
              :disable="readOnly"
              filled
              v-model="buildingMaterials"
              :options="buildingMaterialsOptions"
              multiple
              map-options
              emit-value
              use-chips
              :label="t('building_materials')"
              :hint="t('building_building_material_used_hint')"
              class="q-mb-md"
            />
            <q-select
              :disable="readOnly"
              filled
              v-model="professionals"
              :options="professionalsOptions"
              multiple
              map-options
              emit-value
              use-chips
              :label="t('professionals')"
              :hint="t('building_professionals_hint')"
              class="q-mb-md"
            />

            <div class="text-bold q-mb-sm">{{ t('building_elements') }}</div>
            <q-card flat bordered class="bg-grey-2">
              <q-card-section class="q-pa-none">
                <div
                  v-if="buildingElements?.length === 0"
                  class="text-help q-pt-sm q-pr-md q-pl-md"
                >
                  {{ t('no_building_elements') }}
                </div>
                <q-list separator>
                  <q-item v-for="(element, index) in buildingElements" :key="index">
                    <q-item-section>
                      <building-element-form
                        :disable="readOnly"
                        v-if="buildingElements[index]"
                        v-model="buildingElements[index]"
                        :technical-constructions-options="technicalConstructionsOptions"
                        :professionals-options="professionalsOptions"
                      />
                    </q-item-section>
                    <q-item-section v-if="!readOnly" side>
                      <q-btn
                        rounded
                        dense
                        flat
                        color="negative"
                        :title="t('delete')"
                        icon="delete"
                        @click="onRemoveBuildingElement(index)"
                      />
                    </q-item-section>
                  </q-item>
                </q-list>
              </q-card-section>
              <q-card-actions class="q-pa-md">
                <q-btn
                  v-show="!readOnly"
                  color="primary"
                  icon="add"
                  size="sm"
                  @click="onAddBuildingElement"
                />
              </q-card-actions>
            </q-card>
          </q-tab-panel>
          <q-tab-panel name="credits" class="q-pl-none q-pr-none">
            <authors-input :disable="readOnly" v-model="selected.authors" />
          </q-tab-panel>
        </q-tab-panels>
      </q-card-section>

      <q-separator />

      <q-card-section v-if="!readOnly && isDraft" class="bg-warning q-py-sm q-px-md">
        <q-checkbox
          v-model="termsAccepted"
          :label="t('copyright_confirmation')"
          size="sm"
          class="text-caption"
        />
      </q-card-section>
      <q-separator v-if="!readOnly && isDraft" />

      <q-card-actions class="bg-grey-3">
        <div v-if="!readOnly && isDraft" class="text-hint q-pl-sm" style="max-width: 800px">
          {{ t('terms_and_conditions_reminder') }}
        </div>
        <q-space />
        <div>
          <q-btn
            v-if="readOnly"
            flat
            :label="t('close')"
            color="secondary"
            @click="onCancel"
            v-close-popup
          />
          <q-btn
            v-if="!readOnly"
            flat
            :label="t('cancel')"
            color="secondary"
            @click="onClose"
            :disable="saving"
          />
          <q-btn
            v-if="!readOnly"
            :label="t('save')"
            color="primary"
            @click="onSave"
            :disable="!isValid || !termsAccepted || saving"
            :loading="saving"
          />
        </div>
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type {
  BuildingMaterial,
  Building,
  Professional,
  TechnicalConstruction,
  BuildingElement,
} from '@/models';
import { notifyError } from '@/utils/notify';
import { useDirtyGuard } from '@/utils/dirtyGuard';
import PointMapInput from '@/components/PointMapInput.vue';
import FilesInput from '@/components/FilesInput.vue';
import TaxonomySelect from '@/components/TaxonomySelect.vue';
import BuildingElementForm from '@/components/BuildingElementForm.vue';
import type { Option } from '@/components/models';
import TextInput from '@/components/TextInput.vue';
import AuthorsInput from '@/components/AuthorsInput.vue';
import type { Feature } from '@turf/turf';

interface DialogProps {
  modelValue: boolean;
  item: Building;
  original?: Building | null | undefined;
  readOnly?: boolean;
}

const props = defineProps<DialogProps>();
const emit = defineEmits(['update:modelValue', 'saved']);

const { t } = useI18n();
const filesStore = useFilesStore();
const services = useServices();
const service = services.make('building');
const bmService = services.make('building-material');
const tcService = services.make('technical-construction');
const proService = services.make('professional');
const beService = services.make('building-element');

const showDialog = ref(props.modelValue);
const selected = ref<Building>({
  name: '',
  files: [],
  type: '',
} as Building);
const location = ref<Feature>({} as Feature);
const editMode = ref(false);
const tab = ref('general');
const buildingMaterials = ref<number[]>([]);
const buildingMaterialsOptions = ref<Option[]>([]);
const technicalConstructions = ref([]);
const technicalConstructionsOptions = ref<Option[]>([]);
const professionals = ref<number[]>([]);
const professionalsOptions = ref<Option[]>([]);
const buildingElements = ref<BuildingElement[]>([]);
const saving = ref(false);
const termsAccepted = ref(false);
const { markClean, confirmClose } = useDirtyGuard(() => [
  selected.value,
  buildingMaterials.value,
  professionals.value,
  buildingElements.value,
]);

const isDraft = computed(() => {
  return !selected.value.state || selected.value.state === 'draft';
});

const isValid = computed(() => {
  return (
    selected.value.name &&
    selected.value.description &&
    selected.value.type &&
    selected.value.address &&
    selected.value.files !== undefined &&
    selected.value.files.length >= 1 &&
    selected.value.authors !== undefined &&
    selected.value.authors.length >= 1 &&
    buildingElements.value.every((be) => be.type)
  );
});

onMounted(() => {
  init(props.modelValue);
});

watch(
  () => props.modelValue,
  (value) => init(value),
  { immediate: true },
);

function init(value: boolean) {
  tab.value = 'general';
  if (value) {
    // deep copy
    selected.value = JSON.parse(JSON.stringify(props.item));
    editMode.value = selected.value.id !== undefined;
    location.value = {} as Feature;
    if (selected.value.address) {
      location.value = {
        type: 'Feature',
        properties: {
          addressInput: selected.value.address,
        },
        geometry: {
          type: 'Point',
          coordinates: [selected.value.long || 0, selected.value.lat || 0],
        },
      };
    }

    buildingMaterials.value = [];
    void bmService
      .find({
        $limit: 100,
        $select: ['id', 'name'],
        filter: {},
      })
      .then((res) => {
        buildingMaterialsOptions.value = res.data.map((item: BuildingMaterial) => ({
          label: item.name,
          value: item.id,
        }));
      });
    if (editMode.value) {
      buildingMaterials.value =
        selected.value.building_materials?.map((item: BuildingMaterial) => item.id || 0) || [];
    }

    technicalConstructions.value = [];
    void tcService
      .find({
        $limit: 100,
        $select: ['id', 'name'],
        filter: {},
      })
      .then((res) => {
        technicalConstructionsOptions.value = res.data.map((item: TechnicalConstruction) => ({
          label: item.name,
          value: item.id,
        }));
      });

    professionals.value = [];
    void proService
      .find({
        $limit: 100,
        $select: ['id', 'name'],
        filter: {},
      })
      .then((res) => {
        professionalsOptions.value = res.data.map((item: Professional) => ({
          label: item.name,
          value: item.id,
        }));
      });
    professionals.value =
      selected.value.professionals?.map((item: Professional) => item.id || 0) || [];
    if (selected.value.professional_ids) {
      // merge professional_ids
      professionals.value = [...professionals.value, ...selected.value.professional_ids];
      // remove duplicates
      professionals.value = Array.from(new Set(professionals.value));
    }

    buildingElements.value = [];
    if (editMode.value) {
      void beService
        .find({
          $limit: 100,
          $select: [],
          filter: { building_id: selected.value.id },
        })
        .then((res) => {
          buildingElements.value =
            res.data?.map((be: BuildingElement) => {
              be.professional_ids =
                be.professionals?.map((item: Professional) => item.id || 0) || [];
              delete be.professionals;
              return be;
            }) || [];
          markClean();
        });
    }
  }
  if (selected.value.files === undefined) {
    selected.value.files = [];
  }
  termsAccepted.value = isDraft.value ? false : true;
  if (value) markClean();
  showDialog.value = value;
}

function onHide() {
  showDialog.value = false;
  emit('update:modelValue', false);
}

function onCancel() {
  filesStore.clearFilesToDelete();
}

function onClose() {
  confirmClose(() => {
    onCancel();
    onHide();
  });
}

function onSave() {
  if (selected.value === undefined) return;
  delete selected.value.building_materials;
  selected.value.building_material_ids = buildingMaterials.value;
  delete selected.value.professionals;
  selected.value.professional_ids = professionals.value;
  delete selected.value.building_elements;
  if (buildingElements.value) {
    selected.value.building_elements = buildingElements.value.map((be) => {
      return {
        ...be,
        materials:
          be.materials
            ?.filter((m) => m.building_material_id !== undefined && (m.distance || m.weight))
            .map((m) => {
              return {
                ...m,
                building_element_id: be.id || 0,
              };
            }) || [],
      };
    });
  }
  saving.value = true;
  if (selected.value.id) {
    service
      .update(selected.value.id, selected.value)
      .then(() => {
        void filesStore.deleteFiles();
        emit('saved', selected.value);
        onHide();
      })
      .catch((err) => {
        notifyError(err.message);
      })
      .finally(() => {
        saving.value = false;
      });
  } else {
    service
      .create(selected.value)
      .then(() => {
        void filesStore.deleteFiles();
        emit('saved', selected.value);
        onHide();
      })
      .catch((err) => {
        notifyError(err.message);
      })
      .finally(() => {
        saving.value = false;
      });
  }
}

function onPointInputUpdated(newValue: Feature) {
  if (!selected.value) return;
  if (newValue && newValue.properties && newValue.geometry) {
    selected.value.address = newValue.properties.addressInput;
    selected.value.geom = { point: newValue.geometry.coordinates };
    selected.value.lat = newValue.geometry.coordinates[1];
    selected.value.long = newValue.geometry.coordinates[0];
  } else {
    selected.value.address = undefined;
    selected.value.geom = undefined;
    selected.value.lat = undefined;
    selected.value.long = undefined;
  }
}

function onAddBuildingElement() {
  buildingElements.value.push({
    building_id: selected.value.id,
    technical_construction_id: undefined,
    professional_ids: [],
    materials: [],
  });
}

function onRemoveBuildingElement(index: number) {
  buildingElements.value.splice(index, 1);
}
</script>
