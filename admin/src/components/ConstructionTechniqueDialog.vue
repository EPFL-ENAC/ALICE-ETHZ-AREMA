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
          {{ t('english_language_hint') }}
        </q-banner>
        <q-tabs v-model="tab" dense align="left" no-caps>
          <q-tab name="general" :label="t('general') + ' *'" />
          <q-tab name="multimedia" :label="t('multimedia') + ' *'" />
          <q-tab name="relations" :label="t('relations')" />
          <q-tab name="credits" :label="t('credits') + ' *'" />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab">
          <q-tab-panel name="general" class="q-pl-none q-pr-none">
            <div class="row q-mb-md q-col-gutter-md">
              <div class="col-12 col-sm-4">
                <q-input
                  :disable="readOnly"
                  filled
                  v-model="selected.name"
                  :label="t('name') + ' *'"
                />
              </div>
              <div class="col-12 col-sm-4">
                <taxonomy-select
                  :disable="readOnly"
                  v-model="selected.types"
                  entity-type="technical-construction"
                  path="type"
                  multiple
                  :label="t('types') + ' *'"
                />
              </div>
              <div class="col-12 col-sm-4">
                <taxonomy-select
                  :disable="readOnly"
                  v-model="selected.materials"
                  entity-type="natural-resource"
                  path="type"
                  multiple
                  :label="t('materials')"
                />
              </div>
            </div>
            <text-input
              :disable="readOnly"
              v-model="selected.description"
              required
              :label="t('description') + ' *'"
              help="technical-construction-description"
              :original="original?.description"
              :taxonomy-type="'technical-construction,physical-characteristics'"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.article_top"
              :label="t('article_top')"
              help="technical-construction-article-top"
              :original="original?.article_top"
              :taxonomy-type="'technical-construction,physical-characteristics'"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.article_bottom"
              :label="t('article_bottom')"
              help="technical-construction-article-bottom"
              :original="original?.article_bottom"
              :taxonomy-type="'technical-construction,physical-characteristics'"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.side_note"
              :label="t('side_note')"
              help="technical-construction-side-note"
              :original="original?.side_note"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              v-model="selected.external_links"
              :label="t('external_links')"
              help="technical-construction-links"
              :original="original?.external_links"
              class="q-mb-md"
            />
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
              :hint="t('technical_construction_building_material_constituants_hint')"
              class="q-mb-md"
            />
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
import type { BuildingMaterial, TechnicalConstruction } from '@/models';
import { notifyError } from '@/utils/notify';
import { useDirtyGuard } from '@/utils/dirtyGuard';
import FilesInput from '@/components/FilesInput.vue';
import TaxonomySelect from '@/components/TaxonomySelect.vue';
import TextInput from '@/components/TextInput.vue';
import AuthorsInput from '@/components/AuthorsInput.vue';

interface DialogProps {
  modelValue: boolean;
  item: TechnicalConstruction;
  original?: TechnicalConstruction | undefined;
  readOnly?: boolean;
}

const props = defineProps<DialogProps>();
const emit = defineEmits(['update:modelValue', 'saved']);

const { t } = useI18n();
const filesStore = useFilesStore();
const services = useServices();
const service = services.make('technical-construction');
const bmService = services.make('building-material');

const showDialog = ref(props.modelValue);
const selected = ref<TechnicalConstruction>({
  name: '',
  files: [],
  type: '',
} as TechnicalConstruction);
const editMode = ref(false);
const tab = ref('general');
const buildingMaterials = ref<number[]>([]);
const buildingMaterialsOptions = ref<{ label: string | undefined; value: number | undefined }[]>(
  [],
);
const saving = ref(false);
const termsAccepted = ref(false);
const { markClean, confirmClose } = useDirtyGuard(() => [selected.value, buildingMaterials.value]);

const isDraft = computed(() => {
  return !selected.value.state || selected.value.state === 'draft';
});

const isValid = computed(() => {
  return (
    selected.value.name &&
    selected.value.description &&
    selected.value.types &&
    selected.value.files !== undefined &&
    selected.value.files.length >= 1 &&
    selected.value.authors !== undefined &&
    selected.value.authors.length >= 1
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
    tab.value = 'general';
    buildingMaterials.value = [];
    void bmService
      .find({
        $limit: 100,
        $select: ['id', 'name', 'types'],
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
</script>
