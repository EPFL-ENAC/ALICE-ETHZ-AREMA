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
          <q-tab name="credits" :label="t('credits') + ' *'" />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab">
          <q-tab-panel name="general" class="q-pl-none q-pr-none">
            <div class="row q-mb-md q-col-gutter-md">
              <div class="col-12 col-sm-6">
                <q-input
                  :disable="readOnly"
                  filled
                  v-model="selected.name"
                  :label="t('name') + ' *'"
                />
              </div>
              <div class="col-12 col-sm-6">
                <taxonomy-select
                  :disable="readOnly"
                  v-model="selected.type"
                  entity-type="natural-resource"
                  path="type"
                  :label="t('type') + ' *'"
                />
              </div>
            </div>
            <text-input
              :disable="readOnly"
              :original="original?.description"
              v-model="selected.description"
              required
              :label="t('description') + ' *'"
              help="resource-description"
              :taxonomy-type="'natural-resource'"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              :original="original?.article_top"
              v-model="selected.article_top"
              :label="t('article_top')"
              help="resource-article-top"
              :taxonomy-type="'natural-resource,physical-characteristics'"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              :original="original?.article_bottom"
              v-model="selected.article_bottom"
              :label="t('article_bottom')"
              help="resource-article-bottom"
              :taxonomy-type="'natural-resource,physical-characteristics'"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              :original="original?.side_note"
              v-model="selected.side_note"
              :label="t('side_note')"
              help="resource-side-note"
              :taxonomy-type="'natural-resource,physical-characteristics'"
              class="q-mb-md"
            />
            <text-input
              :disable="readOnly"
              :original="original?.external_links"
              v-model="selected.external_links"
              :label="t('external_links')"
              help="resource-links"
              class="q-mb-md"
            />
          </q-tab-panel>
          <q-tab-panel name="multimedia" class="q-pl-none q-pr-none">
            <files-input :disable="readOnly" v-if="selected.files" v-model="selected.files" />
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
import type { NaturalResource } from '@/models';
import { notifyError } from '@/utils/notify';
import { useDirtyGuard } from '@/utils/dirtyGuard';
import FilesInput from '@/components/FilesInput.vue';
import TaxonomySelect from '@/components/TaxonomySelect.vue';
import TextInput from '@/components/TextInput.vue';
import AuthorsInput from '@/components/AuthorsInput.vue';

interface DialogProps {
  modelValue: boolean;
  item: NaturalResource;
  original?: NaturalResource | null | undefined;
  readOnly?: boolean;
}

const props = defineProps<DialogProps>();
const emit = defineEmits(['update:modelValue', 'saved']);

const { t } = useI18n();

const filesStore = useFilesStore();
const services = useServices();
const service = services.make('natural-resource');

const showDialog = ref(props.modelValue);
const selected = ref<NaturalResource>({
  name: '',
  type: '',
  files: [],
} as NaturalResource);
const editMode = ref(false);
const tab = ref('general');
const saving = ref(false);
const termsAccepted = ref(false);
const { markClean, confirmClose } = useDirtyGuard(() => selected.value);

const isDraft = computed(() => {
  return !selected.value.state || selected.value.state === 'draft';
});

const isValid = computed(() => {
  return (
    selected.value.name &&
    selected.value.description &&
    selected.value.type &&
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
